using System.Buffers.Binary;

namespace DownloadCraft.Core;

public static class MediaClock
{
    // Read the first video PES presentation time from an MPEG-TS piece.
    public static double TsStart(byte[] bytes)
    {
        for (int packet = 0; packet + 188 <= bytes.Length; packet++)
        {
            if (bytes[packet] != 0x47 || (packet + 188 < bytes.Length && bytes[packet + 188] != 0x47)) continue;
            if ((bytes[packet + 1] & 0x40) == 0) { packet += 187; continue; }
            int mode = (bytes[packet + 3] >> 4) & 3;
            if (mode is 0 or 2) { packet += 187; continue; }
            int p = packet + 4;
            if (mode == 3) p += 1 + bytes[p];
            if (p + 14 <= packet + 188 && bytes[p] == 0 && bytes[p + 1] == 0 && bytes[p + 2] == 1 &&
                bytes[p + 3] >= 0xe0 && bytes[p + 3] <= 0xef && (bytes[p + 7] & 0x80) != 0 && bytes[p + 8] >= 5)
            {
                p += 9;
                long pts = ((long)(bytes[p] >> 1 & 7) << 30) | ((long)bytes[p + 1] << 22) |
                    ((long)(bytes[p + 2] >> 1) << 15) | ((long)bytes[p + 3] << 7) | (uint)(bytes[p + 4] >> 1);
                return pts / 90000.0;
            }
            packet += 187;
        }
        throw new MediaException("The video's subtitle timing could not be read. Download again with Subtitles set to None.");
    }

    static byte[] Box(byte[] data, string type)
    {
        for (int i = 0; i + 8 <= data.Length;)
        {
            long length = BinaryPrimitives.ReadUInt32BigEndian(data.AsSpan(i));
            int header = 8;
            if (length == 1 && i + 16 <= data.Length) { length = (long)BinaryPrimitives.ReadUInt64BigEndian(data.AsSpan(i + 8)); header = 16; }
            if (length == 0) length = data.Length - i;
            if (length < header || length > data.Length - i) break;
            string name = System.Text.Encoding.ASCII.GetString(data, i + 4, 4);
            var payload = data.AsSpan(i + header, (int)length - header).ToArray();
            if (name == type) return payload;
            if (name is "moov" or "trak" or "mdia" or "moof" or "traf")
            {
                var nested = Box(payload, type);
                if (nested != null) return nested;
            }
            i += (int)length;
        }
        return null;
    }

    public static double Mp4Start(byte[] piece, byte[] initialization)
    {
        byte[] mdhd = Box(initialization.Length > 0 ? initialization : piece, "mdhd"), tfdt = Box(piece, "tfdt");
        if (mdhd == null || tfdt == null || mdhd.Length < 20 || tfdt.Length < 8)
            throw new MediaException("The video's subtitle timing could not be read. Download again with Subtitles set to None.");
        int scaleOffset = mdhd[0] == 1 ? 20 : 12;
        if (mdhd.Length < scaleOffset + 4 || (tfdt[0] == 1 && tfdt.Length < 12))
            throw new MediaException("Invalid MP4 subtitle timing.");
        uint scale = BinaryPrimitives.ReadUInt32BigEndian(mdhd.AsSpan(scaleOffset));
        double time = tfdt[0] == 1 ? BinaryPrimitives.ReadUInt64BigEndian(tfdt.AsSpan(4)) : BinaryPrimitives.ReadUInt32BigEndian(tfdt.AsSpan(4));
        byte[] trun = Box(piece, "trun");
        if (trun != null && trun.Length >= 8 && BinaryPrimitives.ReadUInt32BigEndian(trun.AsSpan(4)) > 0)
        {
            int flags = (trun[1] << 16) | (trun[2] << 8) | trun[3], p = 8;
            if ((flags & 1) != 0) p += 4;
            if ((flags & 4) != 0) p += 4;
            foreach (int flag in new[] { 0x100, 0x200, 0x400 }) if ((flags & flag) != 0) p += 4;
            if ((flags & 0x800) != 0)
            {
                if (p + 4 > trun.Length) throw new MediaException("Invalid MP4 subtitle timing.");
                time += trun[0] == 1 ? BinaryPrimitives.ReadInt32BigEndian(trun.AsSpan(p)) : BinaryPrimitives.ReadUInt32BigEndian(trun.AsSpan(p));
            }
        }
        if (scale == 0) throw new MediaException("Invalid MP4 subtitle timing.");
        return time / scale;
    }
}
