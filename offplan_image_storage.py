"""Owner-requested image compression; preserve image dimensions and original documents."""
from PIL import Image,ImageOps
from threading import BoundedSemaphore

_COMPRESSION_SLOTS=BoundedSemaphore(2)
_PDF_SLOT=BoundedSemaphore(1)

def compress_brochure(file):
 # A brochure subprocess may use 1 GiB. Never start several concurrently.
 with _PDF_SLOT,_COMPRESSION_SLOTS:return _compress_brochure(file)

def _compress_brochure(file):
 import json,logging,pathlib,subprocess,sys
 output=file.with_suffix('.pdf-part')
 try:
  script=pathlib.Path(__file__).with_name('tools')/'compress_offplan_pdf.py'
  run=subprocess.run([sys.executable,str(script),str(file),str(output)],capture_output=True,text=True,timeout=180,check=True)
  result=json.loads(run.stdout)
  if result.get('compressed') and output.is_file() and output.stat().st_size<file.stat().st_size:
   output.replace(file);return True
  return False
 except (subprocess.SubprocessError,ValueError):
  logging.getLogger(__name__).warning('Brochure kept as original because image compression could not be verified')
  return False
 finally:
  if output.exists():output.unlink()

def compress_image(file,kind):
 if kind not in ('image/jpeg','image/png','image/webp'):return kind,False
 with _COMPRESSION_SLOTS:return _compress_image(file,kind)

def _compress_image(file,kind):
 if kind not in ('image/jpeg','image/png','image/webp'):return kind,False
 output=file.with_suffix('.webp-part')
 try:
  with Image.open(file) as source:
   if getattr(source,'n_frames',1)>1 or source.width*source.height>40000000:return kind,False
   source.load();image=ImageOps.exif_transpose(source)
   image=image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in source.info else 'RGB')
   image.save(output,'WEBP',quality=70,method=4,icc_profile=source.info.get('icc_profile',b''))
   with Image.open(output) as verify:
    verify.load()
    if verify.size!=image.size:raise ValueError('Compressed image dimensions changed')
  if output.stat().st_size>=file.stat().st_size:return kind,False
  output.replace(file);return 'image/webp',True
 finally:
  if output.exists():output.unlink()
