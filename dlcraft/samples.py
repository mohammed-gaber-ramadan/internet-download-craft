"""Free sample files for testing downloads (checked 2026-11-24: all allow resume
and several connections at once).

Sources: NASA image library (public domain), Unsplash (free licence),
test-videos.co.uk (clips of the Blender open movies, Creative Commons)."""

IMAGES = [
    ("Image - NASA Carina Nebula (PNG, 3.3 MB)",
     "https://images-assets.nasa.gov/image/carina_nebula/carina_nebula~orig.png"),
    ("Image - NASA Earth from Apollo 17 (JPG, 1.8 MB)",
     "https://images-assets.nasa.gov/image/as17-148-22727/as17-148-22727~orig.jpg"),
    ("Image - Unsplash mountain lake (JPG, 3.8 MB)",
     "https://images.unsplash.com/photo-1506744038136-46273834b3fb?fm=jpg&q=90&w=6000"),
]
VIDEOS = [
    ("Video - Big Buck Bunny 1080p (MP4, 29 MB)",
     "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4"),
    ("Video - Jellyfish 1080p (MP4, 30 MB)",
     "https://test-videos.co.uk/vids/jellyfish/mp4/h264/1080/Jellyfish_1080_10s_30MB.mp4"),
    ("Video - Sintel 1080p (MP4, 30 MB)",
     "https://test-videos.co.uk/vids/sintel/mp4/h264/1080/Sintel_1080_10s_30MB.mp4"),
]
ALL = IMAGES + VIDEOS

# Links that were tried and did not work from this app (kept for tests/probe_samples.py)
CANDIDATES = []
