"""Languages. English is built in; other languages translate the English text shown in the windows.

Use _("English text") wherever text is shown. Text without a translation stays in English.
Covered in Arabic: the main window (menus, toolbar, categories, columns, statuses, status bar), the tray menu,
the floating window and the most-used windows (add address, download info, video, progress, complete,
delete, history). Native configuration tabs are also covered. The native guide has a separate Arabic
source in guide_ar.py; the classic Python guide remains English. Some tool text remains English."""

LANGUAGES = {"en": "English", "ar": "العربية (Arabic)"}
LANG = "en"

AR = {
    # menus
    "Tasks": "المهام", "File": "ملف", "Downloads": "التنزيلات", "View": "عرض", "Help": "مساعدة",
    "Add new download...": "إضافة تنزيل جديد...", "Add batch download...": "إضافة تنزيل مجمّع...",
    "Add batch download from clipboard": "تنزيل مجمّع من الحافظة", "Run site grabber...": "تشغيل جامع الموقع...",
    "Sample downloads for testing": "تنزيلات تجريبية", "Export download list...": "تصدير قائمة التنزيلات...",
    "Import download list...": "استيراد قائمة التنزيلات...",
    "Browser integration (Chrome, Edge, Firefox)...": "الربط مع المتصفح (كروم، إيدج، فايرفوكس)...",
    "Install / shortcuts / start with Windows...": "التثبيت والاختصارات والتشغيل مع ويندوز...", "Exit": "خروج",
    "Download now": "نزّل الآن", "Stop download": "إيقاف التنزيل", "Remove": "إزالة", "Redownload": "إعادة التنزيل",
    "Open": "فتح", "Open with...": "فتح باستخدام...", "Open folder": "فتح المجلد",
    "Refresh download address...": "تحديث عنوان التنزيل...", "Verify checksum...": "التحقق من البصمة...",
    "Properties": "الخصائص", "Pause all": "إيقاف الكل مؤقتًا", "Stop all": "إيقاف الكل",
    "Delete all completed": "حذف كل المكتملة", "Find...": "بحث...", "Download history...": "سجل التنزيلات...",
    "Scheduler...": "المجدول...", "Start queue": "بدء قائمة الانتظار", "Stop queue": "إيقاف قائمة الانتظار",
    "Speed Limiter": "محدد السرعة", "Turn on": "تشغيل", "Settings...": "الإعدادات...", "Options...": "الخيارات...",
    "Show categories": "إظهار الفئات", "Toolbar": "شريط الأدوات", "Floating speed window": "نافذة السرعة العائمة",
    "Arrange files": "ترتيب الملفات", "By name": "حسب الاسم", "By size": "حسب الحجم", "By status": "حسب الحالة",
    "By last try date": "حسب تاريخ آخر محاولة", "By description": "حسب الوصف", "User Guide": "دليل الاستخدام",
    "Your first download": "تنزيلك الأول", "Practice downloads": "تنزيلات للتدريب", "Troubleshooting": "حل المشكلات",
    "Roadmap - what's coming next": "خطة التطوير - ما القادم", "About Download Craft": "حول Download Craft",
    "Theme": "المظهر", "Light": "فاتح", "Dark": "داكن", "Same as Windows": "مثل ويندوز", "Language": "اللغة",
    # toolbar
    "Add URL": "إضافة رابط", "Resume": "استئناف", "Stop": "إيقاف", "Stop All": "إيقاف الكل", "Delete": "حذف",
    "Delete Co...": "حذف المنتهي", "Options": "الخيارات", "Scheduler": "المجدول", "Start Qu...": "بدء القائمة",
    "Stop Qu...": "إيقاف القائمة", "Grabber": "الجامع", "Batch": "مجمّع", "History": "السجل",
    # categories
    "Categories": "الفئات", "All Downloads": "كل التنزيلات", "Compressed": "مضغوطة", "Documents": "مستندات",
    "Images": "صور", "Music": "موسيقى", "Programs": "برامج", "Video": "فيديو", "General": "عام",
    "Unfinished": "غير مكتملة", "Finished": "المكتملة", "Grabber projects": "مشاريع الجامع", "Queues": "قوائم الانتظار",
    "Main download queue": "قائمة الانتظار الرئيسية", "Synchronization queue": "قائمة المزامنة",
    # list
    "File Name": "اسم الملف", "Q": "ق", "Size": "الحجم", "Status": "الحالة", "Time left": "الوقت المتبقي",
    "Transfer rate": "سرعة النقل", "Last Try Date": "تاريخ آخر محاولة", "Description": "الوصف",
    "Complete": "مكتمل", "Connecting...": "جارٍ الاتصال...", "Queued": "في الانتظار", "Error": "خطأ",
    "Stopped": "متوقف", "Joining...": "جارٍ الدمج...", "Checking sum...": "فحص البصمة...",
    "Virus check...": "فحص الفيروسات...", "Virus found!": "تم العثور على فيروس!", "Bad checksum!": "بصمة غير مطابقة!",
    "Receiving...": "جارٍ الاستلام...", "Paused": "متوقف مؤقتًا",
    "Downloading {n} file(s)": "جارٍ تنزيل {n} ملف",
    "Ready  -  {n} download(s), {done} complete": "جاهز  -  {n} تنزيل، {done} مكتمل",
    "Speed limiter: {kb} KB/sec": "محدد السرعة: {kb} ك.ب/ث", "Total: {rate}": "الإجمالي: {rate}",
    # context menu
    "Move/Rename...": "نقل/إعادة تسمية...", "Resume download": "استئناف التنزيل", "Add to queue": "إضافة إلى قائمة الانتظار",
    "Delete from queue": "إزالة من قائمة الانتظار", "Select all": "تحديد الكل",
    # tray / floating
    "Open Download Craft": "فتح Download Craft", "Stop all downloads": "إيقاف كل التنزيلات",
    "No active downloads": "لا توجد تنزيلات نشطة", "{n} downloading  -  {pct}%": "{n} قيد التنزيل  -  {pct}%",
    "Hide this window": "إخفاء هذه النافذة",
    # add / file info
    "Enter new address to download": "أدخل عنوانًا جديدًا للتنزيل", "Address": "العنوان",
    "Use authorization": "استخدام تسجيل الدخول", "Login": "اسم المستخدم", "Password": "كلمة المرور", "OK": "موافق",
    "Cancel": "إلغاء", "Download File Info": "معلومات ملف التنزيل", "URL": "الرابط", "Category": "الفئة",
    "Save As": "حفظ باسم", "Remember this path for \"{cat}\" category": "تذكّر هذا المسار لفئة \"{cat}\"",
    "Checksum": "البصمة", "Download Later": "التنزيل لاحقًا", "Start Download": "بدء التنزيل",
    "File size:  checking...": "حجم الملف:  جارٍ الفحص...", "File size:  {size}    ({res})": "حجم الملف:  {size}    ({res})",
    "resume supported": "الاستئناف مدعوم", "resume NOT supported": "الاستئناف غير مدعوم",
    "Optional: paste the MD5 / SHA-1 / SHA-256 the website shows, and the file is checked after downloading.":
        "اختياري: الصق بصمة MD5 أو SHA-1 أو SHA-256 الموجودة في الموقع، وسيتم فحص الملف بعد التنزيل.",
    "✓ From the browser": "✓ من المتصفح", " (with your login cookies)": " (مع بيانات تسجيل دخولك)",
    # progress
    "Download status": "حالة التنزيل", "Options on completion": "خيارات عند الاكتمال", "File size": "حجم الملف",
    "Downloaded": "تم تنزيل", "Resume capability": "إمكانية الاستئناف", "Connections": "الاتصالات",
    "<< Hide details": "<< إخفاء التفاصيل", "Show details >>": "إظهار التفاصيل >>", "Pause": "إيقاف مؤقت",
    "Retry": "إعادة المحاولة", "Start positions and download progress by connections": "مواضع البدء وتقدم التنزيل لكل اتصال",
    "N.": "رقم", "Info": "معلومات", "Yes": "نعم", "No": "لا", "Unknown": "غير معروف", "Receiving data...": "جارٍ استلام البيانات...",
    "Use speed limiter for this download": "استخدام محدد السرعة لهذا التنزيل", "Maximum download speed": "أقصى سرعة تنزيل",
    "Apply": "تطبيق", "Show download complete dialog": "إظهار نافذة اكتمال التنزيل",
    "Open the file when the download is complete": "فتح الملف عند اكتمال التنزيل",
    "Done": "انتهى", "Waiting": "في الانتظار",
    # complete / delete
    "Download complete": "اكتمل التنزيل", "The file saved as": "تم حفظ الملف باسم", "Virus check": "فحص الفيروسات",
    "Close": "إغلاق", "Verify checksum": "التحقق من البصمة", "Don't show this dialog again": "لا تُظهر هذه النافذة مرة أخرى",
    "✔ matches - the file is intact": "✔ مطابقة - الملف سليم",
    "✖ does NOT match - the file is damaged or different": "✖ غير مطابقة - الملف تالف أو مختلف",
    "Confirm deletion": "تأكيد الحذف", "Are you sure you want to remove {what} from the list?": "هل تريد إزالة {what} من القائمة؟",
    "{n} selected downloads": "{n} تنزيلات محددة", "Also delete the downloaded file(s) from disk": "حذف الملفات المنزّلة من القرص أيضًا",
    "Unfinished parts are always deleted.": "الأجزاء غير المكتملة تُحذف دائمًا.",
    # video
    "Download video": "تنزيل فيديو", "Reading the video information...": "جارٍ قراءة معلومات الفيديو...",
    "Quality": "الجودة", "Resolution": "الدقة", "Bit rate": "معدل البت", "Estimated size": "الحجم التقديري",
    "Format": "الصيغة", "Audio": "الصوت", "Included in the video": "مضمّن في الفيديو",
    "Download as a normal file": "تنزيل كملف عادي",
    # history
    "Download history": "سجل التنزيلات", "Search": "بحث", "Period": "المدة", "Type": "النوع", "All types": "كل الأنواع",
    "All time": "كل الأوقات", "Today": "اليوم", "Last 7 days": "آخر 7 أيام", "Last 30 days": "آخر 30 يومًا",
    "Finished on": "تاريخ الانتهاء", "Time taken": "المدة المستغرقة", "Average speed": "متوسط السرعة", "Website": "الموقع",
    "Download again": "تنزيل مرة أخرى", "Copy address": "نسخ العنوان", "Remove from history": "إزالة من السجل",
    "Clear history...": "مسح السجل...", "Removing from history never deletes the file.": "الإزالة من السجل لا تحذف الملف أبدًا.",
    "Statistics": "الإحصاءات", "{n} download(s), {size}": "{n} تنزيل، {size}", "{n} file(s)": "{n} ملف",
    "Fastest download": "أسرع تنزيل", "Largest file": "أكبر ملف", "Downloaded per day (last 14 days)":
        "التنزيل اليومي (آخر 14 يومًا)", "By type": "حسب النوع", "Top websites": "أكثر المواقع", "Nothing yet": "لا شيء بعد",
    "The file is no longer at\n{path}": "الملف لم يعد موجودًا في\n{path}",
    "Forget the whole download history?\n\nThe downloaded files stay on your disk.":
        "هل تريد مسح سجل التنزيلات بالكامل؟\n\nستبقى الملفات المنزّلة على القرص.",
    "automatic - finding the best number": "تلقائي - جارٍ إيجاد الأفضل", "automatic - trying more": "تلقائي - تجربة المزيد",
    "automatic - best for this server": "تلقائي - الأفضل لهذا الخادم",
    "automatic - the server asked for fewer": "تلقائي - طلب الخادم عددًا أقل",
    "this server allows only one": "هذا الخادم يسمح باتصال واحد فقط",
    "Reading the video stream...": "جارٍ قراءة بث الفيديو...",
    "Joining the video pieces into one file...": "جارٍ دمج أجزاء الفيديو في ملف واحد...",
    "Connecting...": "جارٍ الاتصال...", "KB/sec": "ك.ب/ث", "MB/sec": "م.ب/ث",
    # time units
    "sec": "ث", "min": "د", "hr": "س", "day(s)": "يوم",
}

# Native settings and guide controls. Keep English keys stable for saved values.
AR.update({
    "Download Craft Configuration": "إعدادات Download Craft",
    "Catching downloads": "التقاط التنزيلات",
    "Watch the clipboard and offer to download copied file links": "مراقبة الحافظة واقتراح تنزيل روابط الملفات المنسوخة",
    "Windows": "النوافذ", "Desktop": "سطح المكتب",
    "Show the progress window when a download starts": "إظهار نافذة التقدم عند بدء التنزيل",
    "Show the 'Download complete' window": "إظهار نافذة اكتمال التنزيل",
    "Closing the window keeps Download Craft running in the tray": "إبقاء Download Craft في منطقة الإعلام عند إغلاق النافذة",
    "Show a Windows notification when a download finishes": "إظهار إشعار ويندوز عند اكتمال التنزيل",
    "Play a sound when a download finishes": "تشغيل صوت عند اكتمال التنزيل",
    "Connection": "الاتصال", "Max. connections number": "أقصى عدد للاتصالات",
    "Find the best number automatically (starts at 8, tries up to 16 or the number above)": "اختيار العدد الأنسب تلقائيًا (يبدأ بثمانية ويجرّب حتى 16 أو الحد المحدد)",
    "Use speed limiter for all downloads": "استخدام محدد السرعة لجميع التنزيلات",
    "Maximum download speed (KB/sec)": "أقصى سرعة تنزيل (ك.ب/ث)",
    "Proxy": "الوكيل", "Port": "المنفذ",
    "Use the Windows proxy settings (recommended)": "استخدام إعدادات وكيل ويندوز (موصى به)",
    "No proxy": "بدون وكيل", "HTTP proxy": "وكيل HTTP", "SOCKS5 proxy": "وكيل SOCKS5",
    "Save To": "الحفظ في", "Default download directory": "مجلد التنزيلات الافتراضي",
    "Browse...": "استعراض...",
    "Save each category in its own folder (Compressed, Documents, Music...)": "حفظ كل فئة في مجلد منفصل (مضغوطة، مستندات، موسيقى...)",
    "Forget remembered category paths": "مسح مسارات الفئات المحفوظة",
    "Remembered category paths were cleared.": "تم مسح مسارات الفئات المحفوظة.",
    "Appearance": "المظهر", "System": "اتباع ويندوز",
    "Arabic includes settings and the User Guide.": "تشمل العربية الإعدادات ودليل الاستخدام.",
    "Video and safety": "الفيديو والأمان",
    "Show browser video download button": "إظهار زر تنزيل الفيديو في المتصفح",
    "Convert video to MP4 when possible": "تحويل الفيديو إلى MP4 عند الإمكان",
    "Use ffmpeg when available": "استخدام ffmpeg عند توفرها",
    "ffmpeg path (blank to find automatically)": "مسار ffmpeg (اتركه فارغًا للبحث التلقائي)",
    "Verify supplied checksums after download": "التحقق من البصمات المحددة بعد التنزيل",
    "Scan downloaded files with Windows Defender": "فحص الملفات المنزّلة باستخدام Windows Defender",
    "Keep download history": "حفظ سجل التنزيلات",
    "User Guide - Download Craft": "دليل استخدام Download Craft",
    "Search the guide...": "ابحث في الدليل...",
    "Previous": "السابق", "Next": "التالي", "Add a download...": "إضافة تنزيل...",
    "Open as web page": "فتح كصفحة ويب", "No matching chapters.": "لا توجد فصول مطابقة.",
    "Download Craft User Guide": "دليل استخدام Download Craft",
    "Web page|*.html": "صفحة ويب|*.html", "Could not export guide": "تعذر تصدير الدليل",
    "Arabic settings and all 21 guide chapters are available. Next: reuse connections for file pieces and add more languages. Later: live recording, subtitles and publishing browser extensions.":
        "تتوفر الإعدادات وجميع فصول الدليل الـ21 بالعربية. التالي: إعادة استخدام الاتصالات لأجزاء الملف وإضافة لغات أخرى. لاحقًا: تسجيل البث المباشر والترجمة النصية ونشر إضافات المتصفح.",
})

TABLES = {"ar": AR}


def set_language(code):
    global LANG
    LANG = code if code in LANGUAGES else "en"


def _(text):
    if LANG == "en":
        return text
    return TABLES.get(LANG, {}).get(text, text)


def rtl():
    return LANG == "ar"


def translate_tree(w):
    """Translate the fixed text of a window and everything in it (labels, buttons, tabs, column titles)."""
    if LANG == "en":
        return
    import tkinter as tk
    try:
        if isinstance(w, (tk.Tk, tk.Toplevel)):
            w.title(_(w.title()))
    except tk.TclError:
        pass
    _translate(w)


def _translate(w):
    import tkinter as tk
    try:
        cls = w.winfo_class()
    except tk.TclError:
        return
    try:
        if cls == "TNotebook":
            for tab in w.tabs():
                w.tab(tab, text=_(w.tab(tab, "text")))
        elif cls == "Treeview":
            for col in ("#0",) + tuple(w["columns"]):
                t = w.heading(col, "text")
                if t:
                    w.heading(col, text=_(t))
        else:
            t = w.cget("text")
            if isinstance(t, str) and t.strip():
                lead = t[:len(t) - len(t.lstrip())]
                tr = _(t.strip())
                if tr != t.strip():
                    w.configure(text=lead + tr)
    except (tk.TclError, AttributeError):
        pass
    for c in w.winfo_children():
        _translate(c)
