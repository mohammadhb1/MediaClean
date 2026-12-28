#define NOMINMAX
#ifndef UNICODE
#define UNICODE
#endif
#define _UNICODE
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <windowsx.h>
#include <dwmapi.h>
#include <gdiplus.h>
#include <d2d1.h>
#include <dwrite.h>
#include <commctrl.h>
#include <shlobj.h>
#include <shellapi.h>
#include <shobjidl.h>
#include <uxtheme.h>
#include <cstdlib>
#include <cstdio>
#include <cstdint>
#include <cmath>
#include <algorithm>
#include <functional>
#include <vector>
#include <string>
#include <fstream>
#include <filesystem>
#include <chrono>
#include <thread>
#include <map>
#include <set>
#include <atomic>
#include <memory>
#include <mutex>
#include <condition_variable>
#include <deque>
#include <nlohmann/json.hpp>
#include <array>
#include <stdexcept>
#include "sdk/LzmaDec.h"
using namespace std;
namespace fs = std::filesystem;
using J = nlohmann::json;
using w = wstring;
using namespace Gdiplus;
