"""Bounded local PDF extraction, with optional OCR; no model or network calls."""
import argparse,csv,io,json,os,pathlib,re,shutil,subprocess,sys,tempfile,logging

GLYPH_CODES=re.compile(r'/gid\d+|\(cid:\d+\)')
ENCODED_CONTROLS=re.compile(r'[\x00-\x06\x08\x0e-\x1f]')
UNMAPPED_UNICODE=re.compile(r'[\ue000-\uf8ff\U000f0000-\U000ffffd\U00100000-\U0010fffd\ufffd]')


def broken_font(text):
 # BEL is a common bullet marker; tabs/newlines/form-feed are layout, not glyphs.
 # PDF fonts can map ordinary letters to private-use glyphs rather than /gid
 # or (cid:) strings. Surrounding readable text does not make that word complete.
 return bool(GLYPH_CODES.search(text) or ENCODED_CONTROLS.search(text) or UNMAPPED_UNICODE.search(text))


def extraction_state(result):
 if result.get('pages_without_text'):return 'needs_ocr'
 if any(result.get(key) for key in ('low_confidence_pages','numeric_conflict_pages','unverified_ocr_pages','unreviewed_empty_pages')):return 'extraction_review'
 return 'extracted'

def native_pages(file):
 if shutil.which('pdftotext'):
  result=subprocess.run(['pdftotext','-enc','UTF-8','-layout',str(file),'-'],capture_output=True,text=True,encoding='utf8',timeout=90,check=True)
  pages=result.stdout.split('\f')
  if pages and not pages[-1].strip():pages.pop()
  return pages,'poppler'
 from pypdf import PdfReader
 reader=PdfReader(file)
 if len(reader.pages)>2000:raise ValueError('Document page limit requires review')
 return [page.extract_text() or '' for page in reader.pages],'pypdf'

def tsv_text(raw):
 lines={};confidence=[]
 for row in csv.DictReader(io.StringIO(raw),delimiter='\t',quoting=csv.QUOTE_NONE):
  text=(row.get('text') or '').strip()
  if not text:continue
  score=float(row.get('conf') or -1)
  if score<0:continue
  key=tuple(row.get(k) for k in ('block_num','par_num','line_num'))
  lines.setdefault(key,[]).append(text);confidence.append(score)
 return '\n'.join(' '.join(words) for words in lines.values()),(sum(confidence)/len(confidence) if confidence else None)

def ocr_page(file,page,cache=None):
 saved=cache/('page-'+str(page)+'.json') if cache else None
 if saved and saved.exists():return json.loads(saved.read_text(encoding='utf8'))
 if not shutil.which('pdftoppm') or not shutil.which('tesseract'):raise RuntimeError('OCR tools are not installed')
 with tempfile.TemporaryDirectory(prefix='saeb-pdf-ocr-') as folder:
  target=pathlib.Path(folder)/'page'
  subprocess.run(['pdftoppm','-f',str(page),'-l',str(page),'-singlefile','-scale-to','2400','-gray','-png',str(file),str(target)],capture_output=True,timeout=45,check=True)
  result=subprocess.run(['tesseract',str(target)+'.png','stdout','-l','eng+ara','--psm','3','tsv'],capture_output=True,text=True,encoding='utf8',timeout=60,check=True,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
  text,confidence=tsv_text(result.stdout)
  value={'text':text,'confidence':confidence,'method':'tesseract-eng-ara-2400-v1'}
 if saved:
  saved.parent.mkdir(parents=True,exist_ok=True);temporary=saved.with_suffix('.part')
  temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8');temporary.replace(saved)
 return value

def extract(file,ocr=False,cache=None):
 pages,engine=native_pages(file)
 if not pages or len(pages)>2000:raise ValueError('Document page count requires review')
 if sum(map(len,pages))>8000000:raise ValueError('Document text limit requires review')
 missing=[];ocr_pages=[];review=[];no_text=[];numeric_conflicts=[];unmapped=[];empty_review=[]
 for index,text in enumerate(pages):
  encoded=broken_font(text)
  if re.search(r'[A-Za-z\u0600-\u06ff]',text) and not encoded:continue
  page=index+1
  if encoded:unmapped.append(page)
  if not ocr:missing.append(page);continue
  try:result=ocr_page(file,page,cache)
  except (subprocess.SubprocessError,RuntimeError,ValueError):
   logging.getLogger(__name__).warning('PDF page %s OCR could not be completed',page)
   missing.append(page);continue
  ocr_pages.append(page)
  if result['text'].strip():
   # Native numeric labels must survive OCR, including an incorrectly read digit.
   native_numbers=set(re.findall(r'\d+(?:[.,:/-]\d+)*',GLYPH_CODES.sub('',text)))
   recognized_numbers=set(re.findall(r'\d+(?:[.,:/-]\d+)*',result['text']))
   if native_numbers-recognized_numbers:
    pages[index]=text+'\n'+result['text'];numeric_conflicts.append(page)
   else:pages[index]=result['text']
   if result['confidence'] is None or result['confidence']<65:review.append(page)
  else:
   no_text.append(page)
   # A floor-plan with clearly visible labels can yield zero OCR words. Empty
   # recognition is not evidence of a blank/photo-only source page.
   missing.append(page);empty_review.append(page)
 text=''.join('\n\nPage '+str(i+1)+'\n'+value for i,value in enumerate(pages))
 if len(text)>8000000:raise ValueError('Document text limit requires review')
 return {'text':text,'pages':len(pages),'pages_without_text':missing,'ocr_pages':ocr_pages,
         'low_confidence_pages':review,'numeric_conflict_pages':numeric_conflicts,'unmapped_glyph_pages':unmapped,'no_text_detected_pages':no_text,
         'unverified_ocr_pages':ocr_pages,'unreviewed_empty_pages':empty_review,'engine':engine}

def main():
 if sys.platform!='win32':
  import resource
  resource.setrlimit(resource.RLIMIT_AS,(1536*1024*1024,1536*1024*1024))
  resource.setrlimit(resource.RLIMIT_CPU,(90,90))
 parser=argparse.ArgumentParser();parser.add_argument('file');parser.add_argument('--ocr',action='store_true');parser.add_argument('--ocr-cache');args=parser.parse_args()
 print(json.dumps(extract(pathlib.Path(args.file),args.ocr,pathlib.Path(args.ocr_cache) if args.ocr_cache else None),ensure_ascii=False))
if __name__=='__main__':main()
