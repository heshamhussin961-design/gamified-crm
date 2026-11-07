"""Compress brochure raster images; preserve text, page geometry and signed originals."""
import json,pathlib,sys,shutil,subprocess
if sys.platform!='win32':
 import resource
 resource.setrlimit(resource.RLIMIT_AS,(1024*1024*1024,1024*1024*1024))
 resource.setrlimit(resource.RLIMIT_CPU,(120,120))
from pypdf import PdfReader,PdfWriter

def text_snapshot(file,reader):
 # Poppler avoids expanding image-heavy content streams into a large Python heap.
 # Use the same extractor before and after, without normalizing or dropping text.
 if shutil.which('pdftotext'):
  result=subprocess.run(['pdftotext','-enc','UTF-8','-layout',str(file),'-'],capture_output=True,timeout=45,check=True)
  return result.stdout
 return [p.extract_text() for p in reader.pages]

def compress(source,destination):
 reader=PdfReader(source)
 if reader.is_encrypted:return {'compressed':False,'reason':'protected_document'}
 if reader.trailer['/Root'].get('/Perms') or any(v.get('/FT')=='/Sig' for v in (reader.get_fields() or {}).values()):return {'compressed':False,'reason':'signed_document'}
 if len(reader.pages)>1000:return {'compressed':False,'reason':'page_limit'}
 def geometry(page):return (list(page.mediabox),list(page.cropbox),page.rotation)
 texts=text_snapshot(source,reader);boxes=[geometry(p) for p in reader.pages]
 writer=PdfWriter(clone_from=source);seen=set();count=0
 for page in writer.pages:
  for image in page.images:
   ref=image.indirect_reference
   if ref is None or ref.idnum in seen:continue
   seen.add(ref.idnum);im=image.image
   if im.mode not in ('RGB','L') or im.width*im.height>40000000 or len(image.data)<30000:continue
   if ref.get_object().get('/SMask') or ref.get_object().get('/Mask'):continue
   image.replace(im,quality=70,optimize=True);count+=1
 if not count:return {'compressed':False,'reason':'no_eligible_images'}
 writer.compress_identical_objects(remove_duplicates=True,remove_unreferenced=True);writer.write(destination)
 after=PdfReader(destination)
 if len(after.pages)!=len(reader.pages) or texts!=text_snapshot(destination,after) or boxes!=[geometry(p) for p in after.pages]:raise ValueError('Brochure text or page geometry changed')
 return {'compressed':destination.stat().st_size<source.stat().st_size,'pages':len(after.pages),'images':count,'text_verified':True,'geometry_verified':True}

if __name__=='__main__':
 print(json.dumps(compress(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))))
