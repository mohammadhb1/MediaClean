package io.github.mohammadhb1.mediaclean;

import android.graphics.SurfaceTexture;
import android.opengl.*;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Surface;

import java.io.IOException;
import java.nio.*;
import static android.opengl.EGL14.*;
import static android.opengl.GLES20.*;
import static android.opengl.GLES11Ext.GL_TEXTURE_EXTERNAL_OES;
import static io.github.mohammadhb1.mediaclean.VisualData.check;

/** An external decoder texture rendered onto the encoder surface, one frame per timestamp. */
final class MovieSurface implements AutoCloseable {
    private static final String VERTEX =
        "attribute vec2 pos; uniform mat4 image; varying vec2 uv;" +
        "void main(){ gl_Position=vec4(pos,0.,1.); uv=(image*vec4(pos*.5+.5,0.,1.)).xy; }";
    private static final String FRAGMENT =
        "#extension GL_OES_EGL_image_external : require\n" +
        "precision mediump float; varying vec2 uv; uniform samplerExternalOES tex;" +
        "void main(){ gl_FragColor=texture2D(tex,uv); }";

    private final HandlerThread callbacks = new HandlerThread("MediaClean-video");
    private EGLDisplay display = EGL_NO_DISPLAY;
    private EGLContext context = EGL_NO_CONTEXT;
    private EGLSurface window = EGL_NO_SURFACE;
    private final float[] matrix = new float[16];
    private final int[] texture = new int[1];
    private final FloatBuffer corners = ByteBuffer.allocateDirect(32).order(ByteOrder.nativeOrder()).asFloatBuffer();
    private Surface encoder, decoder;
    private SurfaceTexture frames;
    private int program, transform;
    private boolean ready;

    private int shader(int type,String text) throws IOException {
        int id = glCreateShader(type);
        glShaderSource(id,text);
        glCompileShader(id);
        int[] status = new int[1];
        glGetShaderiv(id,GL_COMPILE_STATUS,status,0);
        check(status[0]==GL_TRUE,"GPU shader unavailable");
        return id;
    }

    Surface open(Surface target,int width,int height) throws IOException {
        encoder=target;
        display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
        check(display!=EGL_NO_DISPLAY && eglInitialize(display,new int[2],0,new int[2],0),"Cannot initialize EGL");
        int[] attributes={EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_SURFACE_TYPE,EGL_WINDOW_BIT,
                          EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,0x3142,1,EGL_NONE}; // EGL_RECORDABLE_ANDROID
        EGLConfig[] configurations=new EGLConfig[1];
        int[] found=new int[1];
        check(eglChooseConfig(display,attributes,0,configurations,0,1,found,0) && found[0]>0,
              "No recordable graphics configuration");
        context=eglCreateContext(display,configurations[0],EGL_NO_CONTEXT,
                                 new int[]{EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE},0);
        window=eglCreateWindowSurface(display,configurations[0],target,new int[]{EGL_NONE},0);
        check(window!=EGL_NO_SURFACE && context!=EGL_NO_CONTEXT && eglMakeCurrent(display,window,window,context),
              "Cannot prepare GPU scaling");
        int vs=shader(GL_VERTEX_SHADER,VERTEX),fs=shader(GL_FRAGMENT_SHADER,FRAGMENT);
        program=glCreateProgram();
        glAttachShader(program,vs);
        glAttachShader(program,fs);
        glLinkProgram(program);
        glDeleteShader(vs);
        glDeleteShader(fs);
        glGetProgramiv(program,GL_LINK_STATUS,found,0);
        check(found[0]==GL_TRUE,"GPU program unavailable");
        glUseProgram(program);
        glViewport(0,0,width,height);
        int position=glGetAttribLocation(program,"pos");
        transform=glGetUniformLocation(program,"image");
        corners.put(new float[]{-1,-1,1,-1,-1,1,1,1}).position(0);
        glVertexAttribPointer(position,2,GL_FLOAT,false,0,corners);
        glEnableVertexAttribArray(position);
        glActiveTexture(GL_TEXTURE0);
        glUniform1i(glGetUniformLocation(program,"tex"),0);
        glGenTextures(1,texture,0);
        glBindTexture(GL_TEXTURE_EXTERNAL_OES,texture[0]);
        glTexParameteri(GL_TEXTURE_EXTERNAL_OES,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_EXTERNAL_OES,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_EXTERNAL_OES,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_EXTERNAL_OES,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        check(glGetError()==GL_NO_ERROR,"GPU texture unavailable");
        frames=new SurfaceTexture(texture[0]);
        callbacks.start();
        frames.setOnFrameAvailableListener(tex->{
            synchronized (this) { ready=true; notifyAll(); }
        },new Handler(callbacks.getLooper()));
        decoder=new Surface(frames);
        return decoder;
    }

    void draw(long timestampUs) throws Exception {
        synchronized(this) {
            long until=android.os.SystemClock.elapsedRealtime()+5000;
            while(!ready) {
                long remaining=until-android.os.SystemClock.elapsedRealtime();
                check(remaining>0,"Video decoder timed out");
                wait(remaining);
            }
            ready=false;
        }
        frames.updateTexImage();
        frames.getTransformMatrix(matrix);
        glUniformMatrix4fv(transform,1,false,matrix,0);
        glDrawArrays(GL_TRIANGLE_STRIP,0,4);
        check(glGetError()==GL_NO_ERROR && EGLExt.eglPresentationTimeANDROID(display,window,timestampUs*1000)
                && eglSwapBuffers(display,window),"Video encoder surface rejected a frame");
    }

    @Override public void close() {
        if (decoder!=null) decoder.release();
        if (frames!=null) frames.release();
        callbacks.quitSafely();
        if (display!=EGL_NO_DISPLAY) {
            if (program!=0) glDeleteProgram(program);
            if (texture[0]!=0) glDeleteTextures(1,texture,0);
            eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
            if (window!=EGL_NO_SURFACE) eglDestroySurface(display,window);
            if (context!=EGL_NO_CONTEXT) eglDestroyContext(display,context);
            eglReleaseThread();
            eglTerminate(display);
        }
        if (encoder!=null) encoder.release();
    }
}
