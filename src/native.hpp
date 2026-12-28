#include "sdk/Bra.h"
static HINSTANCE instance;
static HWND mainWin;
static fs::path module, homeDir, stage, preferences, control;
static const UINT EVT = WM_APP + 7;
static mutex qm;
static deque<string> pending;
static condition_variable ready;
static bool exiting = false;
struct NativeHandle {
    HANDLE value = nullptr;
    NativeHandle() = default;
    explicit NativeHandle(HANDLE h):value(h){}
    NativeHandle(const NativeHandle&)=delete;
    NativeHandle& operator=(const NativeHandle&)=delete;
    void close() {
        if(value && value!=INVALID_HANDLE_VALUE) CloseHandle(value);
        value=nullptr;
    }
    ~NativeHandle(){close();}
};
static mutex processLock;
static HANDLE childHandle=nullptr, activeJob=nullptr;
static atomic<bool> closing{false};
static condition_variable finished;
static bool workerDone=false;
static void workerPriority(bool low) {
    lock_guard<mutex> lock(processLock);
    if(childHandle) SetPriorityClass(childHandle,low?BELOW_NORMAL_PRIORITY_CLASS:NORMAL_PRIORITY_CLASS);
}
static void waitForShutdown() {
    unique_lock<mutex> lock(processLock);
    if(!finished.wait_for(lock,chrono::seconds(5),[]{return workerDone;}) && activeJob)
        TerminateJobObject(activeJob,1);
}
struct ChildRegistration {
    ChildRegistration(HANDLE child,HANDLE job) {
        lock_guard<mutex> lock(processLock);
        childHandle=child;
        activeJob=job;
    }
    ~ChildRegistration(){
        lock_guard<mutex> lock(processLock);
        childHandle=activeJob=nullptr;
    }
};
static w wide(const string &s) {
    if (s.empty())
        return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), 0, 0);
    w a(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, s.data(), int(s.size()), a.data(), n);
    return a;
}
static string utf(const w &s) {
    if (s.empty())
        return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, s.data(), int(s.size()), 0, 0, 0, 0);
    string a(n, 0);
    WideCharToMultiByte(CP_UTF8, 0, s.data(), int(s.size()), a.data(), n, 0, 0);
    return a;
}
static w str(const J &j) {
    return j.is_string() ? wide(j.get<string>()) : wide(j.dump(2, ' ', false, J::error_handler_t::replace));
}
static w val(const J &j, string key, w d = L"") {
    return j.contains(key) && !j[key].is_null() ? str(j[key]) : d;
}
static w fmt(double d, int decimals = 1) {
    wchar_t s[80];
    swprintf(s, 80, L"%.*f", decimals, d);
    return s;
}
static w sizeStr(double b) {
    const wchar_t *n[] = {L"B", L"KB", L"MB", L"GB", L"TB"};
    int i = 0;
    while (b >= 1024 && i < 4) {
        b /= 1024;
        i++;
    }
    return fmt(b, i ? 1 : 0) + L" " + n[i];
}
static w guid() {
    GUID g;
    CoCreateGuid(&g);
    wchar_t s[64];
    StringFromGUID2(g, s, 64);
    return w(s);
}
// Like worker.move_unique, let the filesystem arbitrate every candidate.
// A preflight exists() check alone would race with other writers.
static fs::path publishExport(const fs::path &tmp, const fs::path &target) {
    const auto parent=target.parent_path();
    const auto stem=target.stem().wstring(), ext=target.extension().wstring();
    for(unsigned i=0; i<100000; ++i) {
        auto path=i ? parent / (stem+L" ("+to_wstring(i)+L")"+ext) : target;
        if(MoveFileExW(tmp.c_str(),path.c_str(),MOVEFILE_WRITE_THROUGH)) return path;
        const auto error=GetLastError();
        if(error==ERROR_FILE_EXISTS || error==ERROR_ALREADY_EXISTS) continue;
        if((error==ERROR_ACCESS_DENIED || error==ERROR_SHARING_VIOLATION) &&
           GetFileAttributesW(path.c_str())!=INVALID_FILE_ATTRIBUTES) continue;
        break;
    }
    return {};
}
static fs::path saveTextExport(const fs::path &target, const string &data) {
    if(data.size()>MAXDWORD) return {};
    const auto tmp=target.parent_path() / (L".mediaclean-"+guid()+L".tmp");
    HANDLE h=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(h==INVALID_HANDLE_VALUE) return {};
    DWORD written=0;
    const bool complete=WriteFile(h,data.data(),DWORD(data.size()),&written,nullptr) && written==data.size();
    const bool closed=CloseHandle(h);
    if(complete && closed) {
        auto saved=publishExport(tmp,target);
        if(!saved.empty()) return saved;
    }
    DeleteFileW(tmp.c_str());
    return {};
}
static J readCfg(fs::path file) {
    ifstream f(file, ios::binary);
    if (!f)
        return J::object();
    auto j = J::parse(f, nullptr, false);
    return j.is_object() ? j : J::object();
}
static bool writeCfg(fs::path file, const J &j) {
    fs::path tmp = file.wstring() + guid() + L".tmp";
    try {
        ofstream f(tmp, ios::binary);
        f << j.dump(2, ' ', false, J::error_handler_t::replace);
        f.close();
        for(int attempt=0; f && attempt<5; ++attempt) {
            if(MoveFileExW(tmp.c_str(), file.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
                return true;
            auto error=GetLastError();
            if(error!=ERROR_SHARING_VIOLATION && error!=ERROR_ACCESS_DENIED) break;
            if(attempt<4) Sleep(8u << attempt);
        }
    } catch (...) {
    }
    DeleteFileW(tmp.c_str());
    return false;
}
static void sendJob(J msg) {
    string line = msg.dump(-1, ' ', true, J::error_handler_t::replace) + "\n";
    {
        lock_guard<mutex> lk(qm);
        pending.push_back(std::move(line));
    }
    ready.notify_all();
}
static void post(J msg) {
    if(closing) return;
    auto e=make_unique<J>(std::move(msg));
    while(!closing) {
        if(PostMessageW(mainWin,EVT,0,(LPARAM)e.get())) {e.release();return;}
        if(GetLastError()!=ERROR_NOT_ENOUGH_QUOTA || e->value("event","")=="progress") return;
        Sleep(12);
    }
}
static w quote(const w &s) {
    w r = L"\"";
    int n = 0;
    for (auto c : s) {
        if (c == L'\\') {
            n++;
            continue;
        }
        r.append(n * (c == L'"' ? 2 : 1), L'\\');
        n = 0;
        if (c == L'"')
            r += L'\\';
        r += c;
    }
    r.append(n * 2, L'\\');
    return r + L'"';
}
static void *allocMem(ISzAllocPtr, size_t s) {
    return malloc(s);
}
static void freeMem(ISzAllocPtr, void *p) {
    free(p);
}
static unsigned packCrc(const Byte* p, size_t n) {
    static const auto table = [] {
        array<unsigned, 256> t{};
        for (unsigned i = 0; i < 256; ++i) {
            unsigned x = i;
            for (int bit = 0; bit < 8; ++bit)
                x = (x >> 1) ^ ((x & 1) ? 0xedb88320U : 0U);
            t[i] = x;
        }
        return t;
    }();
    unsigned c = ~0U;
    for (size_t i = 0; i < n; ++i)
        c = (c >> 8) ^ table[(c ^ p[i]) & 255];
    return ~c;
}
static void unpack() {
    auto r = FindResourceW(instance, MAKEINTRESOURCE(201), RT_RCDATA);
    if (!r)
        throw runtime_error("No runtime package.");
    auto ptr = (const unsigned char *)LockResource(LoadResource(instance, r));
    auto end = ptr + SizeofResource(instance, r);
    const ISzAlloc allocator = {allocMem, freeMem};
    const Byte props[] = {93, 0, 0, 0, 1};
    auto take = [&](const Byte *&p, int n) {
        unsigned v = 0;
        memcpy(&v, p, n);
        p += n;
        return v;
    };
    while (ptr < end) {
        if (end - ptr < 12)
            throw runtime_error("Truncated runtime.");
        SizeT sz = take(ptr, 4), compressed = take(ptr, 4);
        unsigned crc = take(ptr, 4);
        bool bcj = (compressed & 0x80000000) != 0;
        compressed &= 0x7fffffff;
        if (sz > 60000000 || compressed > size_t(end - ptr))
            throw runtime_error("Invalid package size.");
        vector<Byte> mem(sz);
        ELzmaStatus status;
        SizeT input = compressed;
        if (LzmaDecode(mem.data(), &sz, ptr, &input, props, 5, LZMA_FINISH_END, &status, &allocator) != SZ_OK ||
            sz != mem.size())
            throw runtime_error("Truncated data.");
        if (bcj) {
            UInt32 state = 0;
            Z7_BRANCH_CONV_ST_DEC(X86)(mem.data(), sz, 0, &state);
        }
        if (packCrc(mem.data(), sz) != crc)
            throw runtime_error("Package integrity check failed.");
        ptr += compressed;
        const Byte *b = mem.data(), *stop = b + sz;
        while (b < stop) {
            if (stop - b < 6)
                throw runtime_error("Truncated asset.");
            unsigned nl = take(b, 2), len = take(b, 4);
            if (!nl || nl > 900 || size_t(stop - b) < size_t(nl) + len)
                throw runtime_error("Invalid asset.");
            fs::path rel = wide(string((const char *)b, nl));
            b += nl;
            if (rel.is_absolute() || rel.has_root_name() || rel.native().find(L"..") != w::npos ||
                rel.native().find(L':') != w::npos)
                throw runtime_error("Invalid internal path.");
            auto file = stage / rel;
            fs::create_directories(file.parent_path());
            ofstream out(file, ios::binary);
            out.write((const char *)b, len);
            out.close();
            b += len;
            if (!out)
                throw runtime_error("Cannot extract portable runtime. Check TEMP free space.");
        }
    }
}
static DWORD engine(bool cli, vector<w> args) {
    DWORD rc = 1;
    try {
        stage = fs::temp_directory_path() / (L"MediaClean-" + guid());
        if (!CreateDirectoryW(stage.c_str(), nullptr))
            throw runtime_error("Cannot access TEMP.");
        unpack();
        if(closing) throw runtime_error("Closed during startup.");
        SetEnvironmentVariableW(L"MEDIACLEAN_HOME",homeDir.c_str());
        auto codecs=homeDir/L"MediaClean.Codecs"/L"ffmpeg.exe";
        SetEnvironmentVariableW(L"MEDIACLEAN_CODECS",fs::is_regular_file(codecs)?codecs.c_str():nullptr);
        auto python = stage / L"python.exe";
        w cmd = quote(python) + L" -B -X utf8 " + quote(stage / L"worker.py");
        if (cli) {
            for (const w &a : args)
                cmd += L" " + quote(a);
        } else
            cmd += L" --worker";
        SECURITY_ATTRIBUTES sa{sizeof(sa), NULL, TRUE};
        PROCESS_INFORMATION pi{};
        STARTUPINFOW si{};
        si.cb = sizeof(si);
        NativeHandle tx,rx,childIn,childOut,errHandle;
        if (!cli) {
            if (!CreatePipe(&childIn.value, &tx.value, &sa, 0) || !CreatePipe(&rx.value, &childOut.value, &sa, 0))
                throw runtime_error("IPC unavailable.");
            if(!SetHandleInformation(tx.value,HANDLE_FLAG_INHERIT,0) ||
               !SetHandleInformation(rx.value,HANDLE_FLAG_INHERIT,0))
                throw runtime_error("Cannot configure worker pipe.");
            errHandle.value = CreateFileW((stage / L"diagnostic.log").c_str(), GENERIC_WRITE, FILE_SHARE_READ, &sa,
                                    CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
            si.dwFlags = STARTF_USESTDHANDLES;
            if(errHandle.value==INVALID_HANDLE_VALUE) throw runtime_error("Cannot create worker diagnostics.");
            si.hStdInput = childIn.value;
            si.hStdOutput = childOut.value;
            si.hStdError = errHandle.value;
        } else {
            si.dwFlags = STARTF_USESTDHANDLES;
            si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
            si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
            si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        }
        NativeHandle job(CreateJobObjectW(NULL, NULL));
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION ji{};
        ji.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if(!job.value || !SetInformationJobObject(job.value, JobObjectExtendedLimitInformation, &ji, sizeof(ji)))
            throw runtime_error("Cannot create a worker job.");
        if (!CreateProcessW(python.c_str(), cmd.data(), nullptr, nullptr, TRUE,
                            CREATE_SUSPENDED | CREATE_NO_WINDOW, NULL, cli ? nullptr : stage.c_str(), &si, &pi))
            throw runtime_error("Cannot start offline worker. Windows error " + to_string(GetLastError()));
        NativeHandle process(pi.hProcess), startupThread(pi.hThread);
        ChildRegistration active(process.value,job.value);
        if (!AssignProcessToJobObject(job.value,process.value) || closing ||
            ResumeThread(startupThread.value)==DWORD(-1)) {
            TerminateProcess(process.value,1);
            throw runtime_error("Cannot initialize the processing engine.");
        }
        startupThread.close();
        if (!cli) {
            childIn.close();
            childOut.close();
            errHandle.close();
            thread sender([&tx] {
                for (;;) {
                    unique_lock<mutex> lk(qm);
                    ready.wait(lk, [] { return exiting || !pending.empty(); });
                    if (exiting && pending.empty())
                        break;
                    auto line = std::move(pending.front());
                    pending.pop_front();
                    lk.unlock();
                    DWORD n = 0;
                    BOOL ok=WriteFile(tx.value,line.data(),(DWORD)line.size(),&n,0);
                    SecureZeroMemory(line.data(),line.size());
                    if(!ok || n!=line.size()) break;
                }
                tx.close();
            });
            char buf[16384];
            DWORD n;
            string acc;
            while (ReadFile(rx.value, buf, sizeof(buf), &n, 0) && n) {
                acc.append(buf, n);
                size_t first = 0, pos;
                while ((pos = acc.find('\n', first)) != string::npos) {
                    J msg = J::parse(acc.begin() + first, acc.begin() + pos, nullptr, false);
                    if (msg.is_object())
                        post(std::move(msg));
                    first = pos + 1;
                }
                if (first)
                    acc.erase(0, first);
            }
            rx.close();
            {
                lock_guard<mutex> lk(qm);
                exiting = true;
            }
            ready.notify_all();
            sender.join();
        }
        if(WaitForSingleObject(process.value,cli?INFINITE:5000)==WAIT_TIMEOUT)
            TerminateJobObject(job.value,1);
        else if(!GetExitCodeProcess(process.value,&rc)) rc=1;
        if (!cli && rc) {
            ifstream f(stage / L"diagnostic.log");
            string err((istreambuf_iterator<char>(f)), {});
            post({{"event", "fatal"},
                  {"message", err.empty() ? "Processing engine stopped." : err.substr(0, 1800)}});
        }
    } catch (const exception &e) {
        if (!cli)
            post({{"event", "fatal"}, {"message", e.what()}});
        else
            fprintf(stderr, "%s\n", e.what());
    }
    error_code ec;
    if (!stage.empty())
        fs::remove_all(stage, ec);
    {
        lock_guard<mutex> lock(processLock);
        workerDone=true;
    }
    finished.notify_all();
    return rc;
}
