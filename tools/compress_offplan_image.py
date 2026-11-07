"""Short-lived, bounded image compression; caller serializes memory-heavy work."""
import json,pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
if sys.platform!='win32':
 import resource
 resource.setrlimit(resource.RLIMIT_AS,(1024*1024*1024,1024*1024*1024))
 resource.setrlimit(resource.RLIMIT_CPU,(90,90))
from offplan_image_storage import _compress_image
kind,compressed=_compress_image(pathlib.Path(sys.argv[1]),sys.argv[2])
print(json.dumps({'mime':kind,'compressed':compressed}))
