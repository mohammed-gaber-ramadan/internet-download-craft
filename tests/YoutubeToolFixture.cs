// Controlled process fixture. Not yt-dlp/FFmpeg; never included in a release.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
class Fixture
{
    static int Main(string[] args)
    {
        string exe=System.Reflection.Assembly.GetExecutingAssembly().Location;
        if(Path.GetFileName(exe)=="ffmpeg.exe")
        {
            File.WriteAllText(args[0]+".tmp",Process.GetCurrentProcess().Id.ToString());
            File.Move(args[0]+".tmp",args[0]);
            File.WriteAllText(args[0]+".partial","conversion incomplete");
            Thread.Sleep(120000);return 0;
        }
        if(!args.Contains("--no-playlist") || args.Last().Contains("&") || !args.Contains("--ignore-config"))return 7;
        string url=args.Last();
        bool youtube=url.StartsWith("https://www.youtube.com/");
        string id=youtube?url.Substring(url.IndexOf("v=")+2):url.TrimEnd('/').Split('/').Last().Split('?')[0];
        if(id=="unavail0001") {Console.Error.WriteLine("ERROR video unavailable");return 1;}
        if(id=="protect0001") {Console.Error.WriteLine("ERROR DRM protected");return 1;}
        // Other sites: record how the app asked (signed-in cookies, browser identity, post entry).
        string cookies=args.Contains("--cookies")?File.ReadAllText(args[Array.IndexOf(args,"--cookies")+1]):"";
        if(!youtube)
        {
            File.AppendAllText(Path.Combine(Path.GetDirectoryName(exe),"calls.log"),"SITE "+url+
                " cookies="+(cookies.StartsWith("# Netscape HTTP Cookie File") && cookies.Contains("\tsessionid\tsecret")?"yes":"no")+
                " ua="+(args.Contains("--user-agent")?args[Array.IndexOf(args,"--user-agent")+1]:"none")+
                " item="+(args.Contains("--playlist-items")?args[Array.IndexOf(args,"--playlist-items")+1]:"0")+Environment.NewLine);
            if(id.StartsWith("signin") && !cookies.Contains("\tsessionid\tsecret"))
            {Console.Error.WriteLine("ERROR: [Instagram] "+id+": login required. Use --cookies-from-browser or --cookies for the authentication.");return 1;}
            if(args.Contains("--dump-single-json"))
            {
                string formats="\"formats\":[{\"format_id\":\"http-2176\",\"ext\":\"mp4\",\"height\":1080,\"url\":\"https://fixture.example/1080.mp4\"},"+
                    "{\"format_id\":\"http-832\",\"ext\":\"mp4\",\"height\":720,\"url\":\"https://fixture.example/720.mp4\"}]";
                if(id=="multi1")
                    Console.WriteLine("{\"_type\":\"playlist\",\"id\":\"multi1\",\"title\":\"Post with two videos\",\"entries\":["+
                        "{\"id\":\"a\",\"playlist_index\":1,\"title\":\"photo\",\"formats\":[]},"+
                        "{\"id\":\"b\",\"playlist_index\":2,\"title\":\"Second clip\","+formats+"}]}");
                else Console.WriteLine("{\"id\":\""+id+"\",\"title\":\"Site fixture "+id+"\","+formats+"}");
                return 0;
            }
        }
        if(args.Contains("--dump-single-json"))
        {
            if(id=="lookupslow1") Thread.Sleep(120000);
            Console.WriteLine("{\"id\":\""+id+"\",\"title\":\"Authorized fixture\",\"formats\":["+
                "{\"format_id\":\"137\",\"height\":1080,\"vcodec\":\"avc1\",\"acodec\":\"none\",\"url\":\"https://fixture.example/video\"},"+
                "{\"format_id\":\"140\",\"vcodec\":\"none\",\"acodec\":\"aac\",\"url\":\"https://fixture.example/audio\"}]}");return 0;
        }
        string output=args[Array.IndexOf(args,"-o")+1];
        string format=args[Array.IndexOf(args,"-f")+1];
        Directory.CreateDirectory(Path.GetDirectoryName(output));
        File.AppendAllText(Path.Combine(Path.GetDirectoryName(exe),"calls.log"),url+" "+format+Environment.NewLine);
        File.WriteAllText(output.Replace("%(ext)s","part"),"incomplete download");
        if(format=="slow") {Console.WriteLine("[download] 12.0%");Console.Out.Flush();Thread.Sleep(120000);return 0;}
        if(format=="convert")
        {
            string pid=Path.Combine(Path.GetDirectoryName(output),"child.pid");
            using(var p=Process.Start(new ProcessStartInfo(Path.Combine(Path.GetDirectoryName(exe),"ffmpeg.exe"),"\""+pid+"\"") {UseShellExecute=false,CreateNoWindow=true}))
            {Console.WriteLine("[ExtractAudio] Converting");Console.Out.Flush();p.WaitForExit();}return 0;
        }
        string container=args.Contains("--merge-output-format")?args[Array.IndexOf(args,"--merge-output-format")+1]:"mkv";
        string final=output.Replace("%(ext)s",args.Contains("--extract-audio")?"mp3":container);
        File.WriteAllText(final,"completed fixture "+url);Console.WriteLine(final);return 0;
    }
}
