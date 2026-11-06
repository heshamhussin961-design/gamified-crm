"""No network, no model, no document execution; isolated parser resource limits."""
import json,sys
if sys.platform!='win32':
 import resource
 resource.setrlimit(resource.RLIMIT_AS,(1536*1024*1024,1536*1024*1024))
 resource.setrlimit(resource.RLIMIT_CPU,(90,90))
from pypdf import PdfReader

def main():
 reader=PdfReader(sys.argv[1]);pages=[];missing=[];size=0
 if len(reader.pages)>2000:raise ValueError('Document page limit requires review')
 for i,page in enumerate(reader.pages):
  text=page.extract_text() or '';size+=len(text)
  if size>8000000:raise ValueError('Document text limit requires review')
  if not text.strip():missing.append(i+1)
  pages.append(f'\n\nPage {i+1}\n'+text)
 print(json.dumps({'text':''.join(pages),'pages':len(pages),'pages_without_text':missing},ensure_ascii=False))
if __name__=='__main__':main()
