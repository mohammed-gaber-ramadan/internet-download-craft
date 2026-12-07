"""The Download Craft user guide.

Markup (one block per line):
  = Chapter title | icon          a new chapter (icon = a small icon name)
  == Heading                      a section heading
  - text                          a bullet
  1. text                         a numbered step
  > text                          a tip (blue box)
  ! text                          a warning (orange box)
  @ action | Button label | note  a button that does something in the app
  plain text                      a paragraph (lines next to each other are joined)
Inside text: **bold**, `code or address`.
"""

FTP_SAMPLE = "ftp://ftp.gnu.org/gnu/hello/hello-2.12.tar.gz"
FTP_SAMPLE_SHA256 = "cf04af86dc085268c5f4470fbae49b18afbc221b78096aab842d934a76bad0ab"
VIDEO_FILE_SAMPLE = "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4"
VIDEO_FILE_SHA256 = "5b603ec1db36cc15d5e48ab9ea6e72ffd6a65e325f2bb218e9ed298974b453bc"
STREAM_SAMPLE = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8"

GUIDE = r"""
= Welcome to Download Craft | app_logo
Download Craft is a download manager: it fetches files from the internet faster and more reliably than a web browser does, keeps every download organised, and lets you pause, resume and schedule them.
== What it does for you
- **Faster downloads.** Each file is split into parts that are fetched over several connections at the same time. When one connection finishes its part, it helps the slowest one, so all of them stay busy until the end.
- **Never start over.** If your internet drops, the computer restarts or you press Stop, the download continues later from where it stopped.
- **Catches downloads from your browser** (Chrome, Edge and Firefox), including videos playing on web pages.
- **Keeps things tidy.** Files are sorted into folders by type: Compressed, Documents, Images, Music, Programs and Video.
- **Works while you're away.** Queues, a scheduler, and an option to turn the computer off when everything is done.
- **Checks your files.** A virus check after each download, and checksum checking to prove a file is intact.
== How to use this guide
Pick a chapter on the left, or type a word in the search box at the top-left. Use **Previous** and **Next** at the bottom to read it like a book. Grey buttons like the one below do the thing being explained, so you can try it straight away.
@ chapter:first | Start with: Your first download | 1 minute
@ chapter:practice | Practice downloads | safe test files for every feature
> Press **F1** anywhere in Download Craft to open this guide again. To print it or read it in your web browser, press **Open as web page** at the bottom.

= Your first download (in 1 minute) | resume
== The quickest way: copy a link
1. In your web browser, right-click a download link and choose **Copy link address**.
2. Download Craft notices the copied link and opens the **Download File Info** window by itself.
3. Check where the file will be saved (**Save As**), then press **Start Download**.
4. The progress window shows the speed and the time left. When it's done, the **Download complete** window lets you open the file or its folder.
== Or type the address yourself
1. Press **Add URL** on the toolbar (or press **Ctrl+N**).
2. Paste or type the address, then press **OK**.
3. Press **Start Download**.
@ practice:image | Try it: download a NASA photo (1.8 MB) | public domain picture
> The link must point to the file itself (it usually ends in `.zip`, `.exe`, `.pdf`, `.mp4`...). For links that open a web page first, use the browser extension (chapter **Catching downloads from your browser**).

= The main window | folder_all
== The toolbar
- **Add URL** - add a new download by its address.
- **Resume** - continue the selected download(s). **Stop** - pause them. **Stop All** - pause everything.
- **Delete** - remove the selected downloads from the list (you choose whether to delete the files too). **Delete Co...** - remove every finished download from the list; the files stay on your disk.
- **Options** - all settings. **Scheduler** - queues and timers.
- **Start Qu... / Stop Qu...** - start or stop the main download queue.
- **Grabber** - find every file of a chosen type on a website. **Batch** - add many similar addresses at once.
Grey buttons can't be used right now: for example, **Resume** is grey until you select a stopped download.
== Categories (left side)
- **All Downloads** shows everything; open it to see one type only (Compressed, Documents, Images, Music, Programs, Video).
- **Unfinished** and **Finished** split the list by state.
- **Grabber projects** shows files found by the Grabber. **Queues** shows what each queue holds.
Close the panel with the small **x**; bring it back with **View > Show categories**.
== The download list
- **File Name**, **Size**, **Status** (percent done, Complete, Error...), **Time left**, **Transfer rate** (speed), **Last Try Date** and **Description**.
- **Q** shows the queue a file belongs to (1 = main queue, 2 = synchronization queue).
- Click a column title to sort by it; click again to reverse.
- **Double-click** a finished file to see its properties; a running one to show its progress window; a stopped one to resume it.
- **Right-click** a file for everything you can do with it: open, open folder, move or rename, redownload, refresh the address, add to a queue, verify the checksum, properties.
== The status bar
The bottom line tells you what is happening ("Downloading 2 file(s)") and, on the right, the total speed and whether the speed limiter is on.

= Ways to add downloads | add
== 1. Copy a link (automatic)
Copy any link to a file and Download Craft offers to download it. Turn this off in **Options > General** if you don't want it.
== 2. Add URL
Toolbar **Add URL** (Ctrl+N). Tick **Use authorization** when the site needs a user name and password.
== 3. From your browser
With the browser extension installed, clicking a download link in Chrome, Edge or Firefox opens Download Craft's window instead of the browser's own download. See the chapter **Catching downloads from your browser**.
== 4. Batch download (many similar files)
Use **Batch** when files are numbered, like `photo001.jpg` to `photo120.jpg`:
1. Press **Batch**.
2. Type the address with a `*` where the number goes: `https://example.com/photos/photo*.jpg`.
3. Choose the numbers (from 1 to 120) and the **wildcard size** (3 makes 001, 002...).
4. Press **Preview**, then **Add to queue**.
The second tab, **List of addresses**, accepts any list of links, one per line. **Tasks > Add batch download from clipboard** fills it from copied text.
@ practice:batch | Try it: add a list of practice files | opens the Batch window
== 5. Grabber (every file on a page)
See the chapter **Grabbing all files from a website**.
== 6. Import a list
**Tasks > Import download list** reads a text file with one address per line. **Tasks > Export download list** saves yours.
== The Download File Info window
- **Category** decides the folder. Tick **Remember this path** to always use a folder you chose for that category.
- **Save As** - the folder and file name. Press **...** to pick another place.
- **Description** - your own note, shown in the list.
- **Checksum** - optional; see the chapter **Safety: virus check and checksums**.
- **Start Download** begins now. **Download Later** puts the file in a queue (choose which).

= Watching a download | Programs
== The progress window
It opens when a download starts (turn that off in **Options > General**). It shows:
- **Status**, **File size**, **Downloaded** (with percent), **Transfer rate**, **Time left**.
- **Resume capability** - **Yes** means the server lets the download continue after a pause. **No** means a paused download must start again from the beginning.
- **Show details** shows each connection: the bar marks where each part starts (red lines) and how much of it is done (blue), and the table shows what every connection is doing.
== Pause, resume, cancel
- **Pause** stops the download and keeps everything downloaded so far. Press **Resume** (same button) to continue.
- **Cancel** closes the window and pauses the download; it stays in the list.
- Closing the progress window does not stop the download. Double-click it in the list to see the window again.
== Speed limiter for one download
On the **Speed Limiter** tab, tick **Use speed limiter** and enter the most KB per second it may use, so other programs or video calls stay smooth. There is also a limiter for all downloads: **Downloads > Speed Limiter**.
== When a link stops working
Some sites give links that expire after a while. Right-click the download, choose **Refresh download address**, and paste a fresh link to the same file (copy it again from the website). The download continues where it stopped.

= When a download finishes | folder_done
The **Download complete** window offers:
- **Open** - open the file with its usual program. **Open with...** - choose the program.
- **Open folder** - show the file in File Explorer.
- **Verify checksum** - prove the file is intact (see **Safety**).
- **Virus check** and **Checksum** lines tell you what the automatic checks found.
Tick **Don't show this dialog again** if you prefer silence; a Windows notification and a sound still tell you (both can be turned off in **Options > General**).
== Where are my files?
Normally in your **Downloads** folder, inside a folder for each type: `Downloads\Compressed`, `Downloads\Documents`, `Downloads\Images`, `Downloads\Music`, `Downloads\Programs` and `Downloads\Video`. Change it in **Options > Save To**.
@ open_downloads | Open my Downloads folder |

= Catching downloads from your browser | grabber
The Download Craft extension connects your browser to the app. Once it is added:
- Clicking a download link sends it to Download Craft automatically (before the browser saves anything).
- Right-clicking a link, picture or video shows **Download with Download Craft**.
- Right-clicking a page shows **Download all links with Download Craft**.
- Videos get a **Download this video** button (see **Downloading videos**).
- Your login for the site comes along, so downloads that need you signed in work.
== Adding the extension to Chrome or Edge
1. In Download Craft choose **Tasks > Browser integration**.
2. Press **Open the extensions page** (or type `chrome://extensions` / `edge://extensions` in the address bar).
3. Turn on **Developer mode**.
4. Press **Load unpacked** and choose the folder shown in the Browser integration window (**Copy folder path** helps).
5. Pin the Download Craft button next to the address bar.
@ browser | Open Browser integration | steps for Chrome, Edge and Firefox
== Firefox
In Firefox type `about:debugging`, choose **This Firefox**, press **Load Temporary Add-on** and open `manifest.json` from the Firefox folder shown in the Browser integration window.
! Firefox removes add-ons loaded this way when it closes. Load it again after restarting Firefox (a signed version that stays installed is on the roadmap).
== The extension's button
Click the Download Craft button in the browser's toolbar to see whether the app is connected, the videos found on the current page, and two settings:
- **Catch downloads automatically** - turn it off to let the browser download files itself for a while.
- **Ignore files smaller than ... KB** - small files stay in the browser.
> Download Craft must be running (it can sit in the tray) for the browser to hand downloads over. If it isn't, the browser simply downloads the file itself.

= Downloading videos | Video
== Videos on web pages
1. Play the video for a few seconds.
2. A blue **Download this video** button appears at the top-right of the video. Click it.
3. If the page has several videos, pick one from the little menu.
4. Download Craft opens the **Download video** window.
The browser's Download Craft button also lists the videos found on the page, and its badge shows how many.
== Choosing the quality
Most sites stream videos in many small pieces and several qualities. The **Download video** window lists them with **Resolution**, **Bit rate** and **Estimated size**: pick one, choose the **Audio** (language) if there is a choice, check **Save As** and press **Start Download**. The pieces are downloaded over many connections at once and joined into one MP4 file.
@ practice:stream | Try it: a public test video stream | Big Buck Bunny, choose any quality
== Good to know
- **ffmpeg** (a free video tool) is used when it is installed, to save MP4 files and join separate picture and sound. Without it, most videos are still joined; some are saved as `.ts`, which VLC and most players open. See **Options > Video**.
- Videos protected against copying (DRM), such as on Netflix or Disney+, are not downloaded. Neither are live broadcasts, nor sites with their own protected players (such as YouTube).
! Only download videos you have the right to keep: your own, freely licensed ones, or ones the site allows you to download.

= Queues and the Scheduler | queue
A queue is a waiting line: files in it are downloaded one after another (or a few at a time), so they don't fight for your connection.
== Putting files in a queue
- In the Download File Info window press **Download Later** and choose a queue.
- Or right-click files in the list and choose **Add to queue**.
- **Start Qu...** on the toolbar starts the main queue; **Stop Qu...** stops it.
== The Scheduler
Press **Scheduler** on the toolbar. Choose a queue on the left, then on the **Schedule** tab:
- **Start download at** - the time the queue starts by itself. Choose **One-time** or **Daily** (and which days).
- **Stop download at** - for example to stop before you start working in the morning.
- **Download N files at the same time**.
- **When done** - do nothing, close Download Craft, or turn off the computer (Windows waits 60 seconds; run `shutdown /a` to cancel).
The **Files in the queue** tab shows what's waiting; use **Move up** / **Move down** to change the order. **New queue** creates another queue.
> Typical use: add large files during the day with **Download Later**, and let the queue start at night when nobody needs the internet.
@ scheduler | Open the Scheduler |

= Keeping files up to date (Synchronization) | folder_unfinished
The **Synchronization queue** watches files that change on their website, such as a price list, a timetable, or a program's latest installer.
1. Download the file once, putting it in the **Synchronization queue** (Download Later > Synchronization queue, or right-click > Add to queue).
2. In the **Scheduler**, choose **Synchronization queue** and tick **Check finished files on their websites every 24 hours** (any number of hours).
3. Download Craft asks the website whether each file changed (its size, date or version tag). If it did, the new version is downloaded over the old one.
Press **Check now** to check immediately. The **Files in the queue** tab shows each file's **Last check** result, such as "Up to date" or "New version found".

= FTP downloads | Compressed
**FTP** is an older way of sharing files that many universities, companies and software projects still use. FTP addresses start with `ftp://` instead of `https://`.
Download Craft treats FTP like any other download: it uses several connections at once, shows the progress, and can pause and resume.
== Try it now (safe and free)
The GNU project shares its free software on a public FTP server. This button downloads a small program package (about 1 MB):
@ practice:ftp | Try it: download from a public FTP server | ftp.gnu.org, 994 KB
Or do it by hand:
1. Press **Add URL**.
2. Paste `ftp://ftp.gnu.org/gnu/hello/hello-2.12.tar.gz` and press **OK**.
3. The Download File Info window shows the size and **resume supported**. Press **Start Download**.
4. When it finishes, the file is in `Downloads\Compressed`.
> To check it arrived intact, paste this SHA-256 checksum in the **Checksum** box before starting: `cf04af86dc085268c5f4470fbae49b18afbc221b78096aab842d934a76bad0ab`. The practice button above does that for you.
== FTP servers that need a login
Put the user name and password in the address: `ftp://username:password@ftp.example.com/folder/file.zip`. Ask the server's owner for these details. Without them, Download Craft logs in as a guest ("anonymous"), which public servers accept.
== If an FTP download doesn't start
- Some networks (offices, some Wi-Fi) block FTP. Try another network, or ask your administrator.
- **FTP server: 550** means the file isn't there, or you may not read it; check the address.
- FTP works through a SOCKS5 proxy but not through an HTTP proxy (see **Proxy and network settings**).

= Grabbing all files from a website | grabber
The **Grabber** reads a web page and lists every file of the types you choose, such as all PDFs in a course page or all pictures in a gallery.
1. Press **Grabber** on the toolbar.
2. Paste the page's address into **Start page address**.
3. In **File types**, keep or change the list (for example `pdf docx pptx`).
4. Tick **Also explore pages linked from the start page** to look one level deeper on the same site.
5. Press **Grab**. Untick what you don't want, then press **Download checked**.
The files go into the main queue, which starts at once; they are also listed under **Grabber projects**.
> In the browser, right-click a page and choose **Download all links with Download Craft** for the same thing on the page you're looking at.

= Safety: virus check and checksums | Documents
== Virus check
Every finished file of a risky type (programs, archives, Office files with macros, PDFs...) is checked by **Microsoft Defender**, the antivirus built into Windows. The result appears in the Download complete window. If a threat is found, a warning appears, the file is marked **Virus found!** in red, and Defender deals with it.
In **Options > Safety** you can turn it off, choose the file types, or use another antivirus program (with `[FILE]` where the file name goes).
== Checksums: proving a file is intact
Many download pages show a long code called a **checksum** or **hash** (MD5, SHA-1 or SHA-256), such as `cf04af86dc08...`. If your file gives the same code, it is exactly the file the website published: nothing was damaged on the way and nobody changed it.
- **Before downloading:** paste the code in the **Checksum** box of the Download File Info window. After downloading, Download Craft checks it and shows the result. A mismatch is marked **Bad checksum!** in red.
- **After downloading:** right-click the file and choose **Verify checksum**. It calculates MD5, SHA-1 and SHA-256; paste the website's code into **Compare with** to see a clear yes or no.
@ practice:checksum | Try it: a download with a checksum check | a 30 MB test video
! If a checksum doesn't match, don't open the file. Download it again; if it still doesn't match, the file on the website may have been tampered with.

= Proxy and network settings | Programs
A **proxy** is a computer your connection goes through, common in companies and schools. Most people never need to change anything here.
Open **Options > Proxy**:
- **Use the Windows proxy settings** (recommended) - the same as your browser uses.
- **No proxy** - always connect directly.
- **HTTP proxy** or **SOCKS5 proxy** - enter the **Address** and **Port** your administrator gave you, and a **User name** and **Password** if needed. The password is stored encrypted for your Windows account.
- **Don't use the proxy for** - addresses reached directly (your own computer is always on this list).
Press **Test the connection** to check the settings before pressing **OK**.
@ options:Proxy | Open Options > Proxy |

= Getting the best speed | resume
- **Automatic connections** (on by default): each download starts with 4 connections and adds 2 more while that makes it faster, up to **Max. connections number**. When more stop helping, or the server says it is busy, it settles on the best number. The progress window's **Connections** line shows what it chose and why.
- Turn this off in **Options > Connection** to always use exactly the number you set (up to 32).
- New connections to the same website reuse the previous secure session, so they start faster.
- More connections help most when the server limits the speed of each connection, which many do. If your internet line is already full with one connection, more won't make it faster.
- **Resume capability: No** means that server sends the file over one connection only.
- Several downloads at once share your line. Queues ("Download N files at the same time") keep the total sensible.
- Use the **speed limiter** (Downloads > Speed Limiter) when you need bandwidth for other things.
> Compare: download the same large file with 1 connection and then with 8 (Options > Connection). On servers that limit each connection, 8 can be several times faster.

= Tray, floating window and starting with Windows | app_logo
== The tray icon
Closing the main window keeps Download Craft running in the **notification area** (next to the clock), so downloads continue. Double-click the icon to open the window again; right-click it for a menu with **Exit**. To quit for real, use **Tasks > Exit** or the tray menu's **Exit**.
== Floating speed window
**View > Floating speed window** shows a small always-on-top box with the total speed and progress. Drag it anywhere; double-click it to open Download Craft; right-click it for a menu.
== Install, shortcuts and start with Windows
**Tasks > Install / shortcuts / start with Windows** adds a Start menu shortcut, a desktop shortcut, and (if you like) starts Download Craft quietly in the tray when Windows starts.
@ install | Open the Install window |
== Notifications and sounds
A Windows notification and a short sound tell you when a download finishes. Turn them off in **Options > General**.

= History, dark look and languages | history
== Download history
**Downloads > Download history** (Ctrl+H, or **History** on the toolbar) remembers every finished download, even after you remove it from the list.
- **Downloads** tab: search by name, address or description; choose a period (today, last 7 or 30 days) and a type. Open the file or its folder, download it again, copy its address, or remove it from the history (the file itself is never deleted).
- **Statistics** tab: how much you downloaded today, this week, this month and in total; your average speed, fastest download and largest file; a chart of the last 14 days; and which types and websites you download from most.
Turn the history off in **Options > General**.
@ history | Open the download history |
== Dark look
**View > Theme**: **Light** (the classic Windows look), **Dark**, or **Same as Windows** (follows your Windows colour setting). Download Craft offers to restart to apply it; running downloads pause and continue by themselves after the restart.
== Languages
**View > Language** switches between **English** and **Arabic (العربية)**. The main window, menus, toolbar, the download, progress, video, complete and history windows are translated. In the native .NET version, **Options > Appearance** also changes the language, and all configuration tabs and all 21 chapters of this guide are available in Arabic with right-to-left reading, Arabic search and printable export. The classic Python guide remains English.
== Secure websites
Download Craft checks every secure website's certificate. If its own check refuses a site that your browser opens, Windows is asked to check it the way browsers do, so such sites work too, while expired, mismatched or untrusted certificates are still refused. Turn this off in **Options > Proxy** if your administrator asks you to.

= All settings explained | Documents
Open them with **Options** on the toolbar.
- **General** - watch the clipboard for links; show the progress and complete windows; tray, notification, sound, start with Windows.
- **Connection** - connection type and **Max. connections number**; the speed limiter for all downloads.
- **Save To** - the main download folder; one folder per category; remembered category folders.
- **File types** - which endings belong to which category (and are caught from the clipboard).
- **Video** - the Download this video button; save as MP4; where ffmpeg is.
- **Proxy** - see **Proxy and network settings**.
- **Safety** - virus check and checksum settings.
@ options:General | Open Options |

= Keyboard and mouse shortcuts | Documents
- **F1** - this guide.
- **Ctrl+H** - download history.
- **Ctrl+N** - add a new download.
- **Ctrl+F** - find a download by name, address or description.
- **Ctrl+A** - select all downloads. **Delete** - remove the selected ones.
- **Enter** or **double-click** - open the properties, progress or resume, depending on the download.
- **Right-click** - everything you can do with the selected downloads.
- **Esc** - close the current window.

= Practice downloads (try every feature) | Music
These test files are free, safe and made for testing. Each button opens the usual window, so you also learn the steps.
@ practice:image | Picture from NASA (1.8 MB) | public domain
@ practice:video_file | Video file, 30 MB, with a checksum check | Big Buck Bunny test clip
@ practice:ftp | FTP download from ftp.gnu.org (1 MB) | with a checksum check
@ practice:stream | Streaming video - choose the quality | Mux public test stream
@ practice:batch | Batch: a list of six practice files | opens the Batch window
@ practice:queue | Put all practice files in the queue and start it | watch the queue work
== Things to try with them
1. Start the 30 MB video and press **Pause** halfway; press **Resume** and see it continue.
2. Open **Show details** in the progress window to watch the connections share the file.
3. Download the same file with 1 and with 8 connections (Options > Connection) and compare the speed.
4. Right-click a finished file and choose **Verify checksum**.
5. Add the FTP file to the **Synchronization queue** and press **Check now** in the Scheduler.

= Troubleshooting and questions | folder
== The download stays at "Connecting..."
The server isn't answering. Check your internet connection, the address, and (in offices) **Options > Proxy**. Download Craft keeps retrying for a while by itself.
== "Resume capability: No"
That server doesn't allow continuing. The file still downloads, but over one connection, and a pause means starting over.
== Error 403 or 404
403: the site refuses (the link may have expired, or need a login: catch it from the browser so your login comes along, or use **Refresh download address**). 404: the file isn't there.
== The browser doesn't hand over downloads
Make sure Download Craft is running (tray icon), the extension is added and **Catch downloads automatically** is on in its button. After updating Download Craft, press the reload icon of the extension in `chrome://extensions`.
== "This video is protected (DRM)"
The site protects the video against copying, and Download Craft respects that.
== A site's secure address is refused
Download Craft asks Windows to check certificates it can't confirm itself, as browsers do. If a site is still refused, its certificate really is expired, issued for another name, or not trusted: don't download from it unless you know why.
== Where are the settings and the list stored?
In your Windows user folder (`%APPDATA%\DownloadCraft`). Downloads that are still running are saved there regularly, so nothing is lost if the computer stops.
@ roadmap | What's coming next (roadmap) |
"""
