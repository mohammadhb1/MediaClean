package io.github.mohammadhb1.mediaclean;
import java.nio.*;
import java.io.*;
import java.util.Random;

public class Mp3Smoke {
    public static void main(String[] args)throws Exception{
        for(int channels:new int[]{1,2})for(String mode:new String[]{"320","v0","v2"}){
            File out=new File(args[0],mode+"-"+channels+".mp3");
            try(Mp3Writer w=new Mp3Writer(out,44100,channels,mode)){
                Random random=new Random(41);
                for(int t=0;t<30;t++){
                    ByteBuffer b=ByteBuffer.allocate(4410*channels*2).order(ByteOrder.LITTLE_ENDIAN);
                    for(int i=0;i<4410*channels;i++)b.putShort((short)(random.nextInt(4096)-2048));
                    b.flip();w.write(b);
                }
            }
            if(out.length()<2000)throw new AssertionError("No MP3 output");
            System.out.println("PASS "+out.getName()+" "+out.length());
        }
    }
}
