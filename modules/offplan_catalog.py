"""Authenticated catalogue reads, separate from existing manual project edits."""
from flask import Blueprint,request,send_file,Response
import core
from core import check_role
import offplan_catalog as catalog
bp=Blueprint('offplan_catalog',__name__)

def organization():
 org=core.get_tenant() or core._org_for_user(request.user_id)
 if not org:raise PermissionError('Company is required')
 return str(org)

@bp.route('/api/offplan/catalog',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_search():
 try:
  data=catalog.search(organization(),request.args.get('q',''),request.args.get('region',''),request.args.get('developer',''),request.args.get('max_price'),request.args.get('offset',0),request.args.get('limit',24),request.args.get('developer_id',''),**{k:request.args.get(k,default) for k,default in [('sale_status',''),('construction_status',''),('date_field','construction_start'),('date_from',''),('date_to',''),('sort_order','desc')]})
  from offplan_assets import replace_urls
  data,_=replace_urls(organization(),data)
  return core.success_response(data)
 except (ValueError,TypeError):return core.error_response('قيم البحث غير صالحة',400)
 except Exception:return core.error_response('تعذر قراءة كتالوج المشاريع',503)

@bp.route('/api/offplan/catalog/status',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_status():
 try:
  org=organization();result=catalog.overview(org)
  result['server_refresh']=core.get_setting('source_refresh_server:'+org,None,fresh=True)
  return core.success_response(result)
 except Exception:return core.error_response('تعذر قراءة حالة تحديث المشاريع',503)

@bp.route('/api/offplan/catalog/map',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_map():
 try:
  from offplan_assets import replace_urls
  data,_=replace_urls(organization(),catalog.map_projects(organization()))
  return core.success_response(data)
 except Exception:return core.error_response('تعذر قراءة مواقع المشاريع',503)

@bp.route('/api/offplan/catalog/developers',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_developers():
 try:return core.success_response(catalog.developer_choices(organization()))
 except Exception:return core.error_response('تعذر قراءة قائمة المطورين',503)

@bp.route('/api/offplan/catalog/<project_id>',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_detail(project_id):
 try:
  row=catalog.details(organization(),project_id)
  if row:
   from offplan_assets import replace_urls,source_urls,signed_url,file_manifest
   row['download_files']=file_manifest(organization(),row.get('original') or {},row.get('arabic') if row.get('source_hash')==row.get('translation_source_hash') else None)
   with catalog.connection() as conn,conn.cursor() as q:
    q.execute("SELECT source_url,asset_key,text_status FROM offplan_catalog_assets WHERE organization_id=%s AND mime='application/pdf' AND source_url=ANY(%s)",(organization(),source_urls(row)))
    row['document_translations']=[{'source_url':r[0],'status':r[2] or 'pending','arabic_url':signed_url(organization(),r[1])+'&format=arabic' if r[2]=='translated' else None} for r in q.fetchall()]
   row,archive=replace_urls(organization(),row);row['local_archive']=archive
  return core.success_response({'project':row}) if row else core.error_response('المشروع غير موجود',404)
 except Exception:return core.error_response('تعذر قراءة تفاصيل المشروع',503)

@bp.route('/api/offplan/catalog-assets/<uuid:org>/<key>',methods=['GET'])
def catalogue_asset(org,key):
 from offplan_assets import verify_signature,path,stream_source_download
 if not verify_signature(str(org),key,request.args.get('expires'),request.args.get('signature')):return core.error_response('رابط الملف غير صالح أو منتهي',403)
 with catalog.connection() as conn,conn.cursor() as q:
  q.execute("SELECT mime,arabic_text,text_status,status,source_url FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s",(str(org),key));row=q.fetchone()
 if not row:return core.error_response('الملف غير موجود',404)
 force_download=request.args.get('download')=='1'
 if row[3]!='ready' or not path(org,key).is_file():
  if not force_download:return core.error_response('النسخة المحلية غير موجودة',404)
  try:response=stream_source_download(row[4])
  except Exception:return core.error_response('تعذر تحميل الملف من المصدر الآن',502)
  response.headers.update({'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-store','Content-Security-Policy':"sandbox; default-src 'none'"})
  return response
 kind=row[0];inline=kind in ('image/jpeg','image/png','image/webp','image/gif','application/pdf','video/mp4')
 if request.args.get('format')=='arabic':
  if row[2]!='translated':return core.error_response('ترجمة المستند غير جاهزة',404)
  response=Response(row[1],content_type='text/plain; charset=utf-8')
  response.headers['Content-Disposition']='attachment; filename="document-ar.txt"'
 else:
  from urllib.parse import urlparse,unquote
  from pathlib import Path
  import re
  filename=re.sub(r'[^A-Za-z0-9._-]','_',Path(unquote(urlparse(row[4]).path)).name)[:120] or key
  if kind=='application/pdf' and not filename.lower().endswith('.pdf'):filename+='.pdf'
  if kind=='image/webp':filename=Path(filename).stem+'.webp'
  response=send_file(path(org,key),mimetype=kind,as_attachment=force_download or not inline,download_name=filename,conditional=True)
 response.headers.update({'X-Content-Type-Options':'nosniff','Cache-Control':'private, max-age=3600','Content-Security-Policy':"sandbox; default-src 'none'"})
 return response


@bp.route('/api/shared-projects', methods=['GET'])
@core.require_auth
def shared_projects():
    """Member-only, read-only directory. The tenant's own projects never populate this feed."""
    from shared_project_directory import catalogue_page
    try:
        if not organization():
            return core.error_response('مطلوب حساب شركة', 403)
    except PermissionError:
        return core.error_response('مطلوب حساب شركة', 403)
    except Exception:
        return core.error_response('تعذر التأكد من الشركة', 503)
    try:
        query = request.args.get('q', '')
        offset = int(request.args.get('offset', 0))
        limit = int(request.args.get('limit', 12))
        if len(query) > 96 or offset < 0 or not 1 <= limit <= 60:
            raise ValueError
    except ValueError:
        return core.error_response('قيم البحث غير صالحة', 400)
    try:
        data = catalogue_page(query, offset, limit, with_revision=request.args.get("with_revision") == "1")
    except (OSError, ValueError, TypeError, RecursionError):
        return core.error_response('تعذر تحميل دليل المشاريع المشتركة', 503)
    response, status = core.success_response(data)
    response.headers["Cache-Control"] = "private, no-store"
    return response, status
