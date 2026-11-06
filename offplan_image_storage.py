"""Owner-requested image compression; preserve image dimensions and original documents."""
from PIL import Image,ImageOps

def compress_image(file,kind):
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
