from app.services.video import SUPPORTED
def test_formats(): assert {'.mp4','.mov','.avi','.mkv','.webm'} <= SUPPORTED
