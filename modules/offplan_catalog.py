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
  data=catalog.search(organization(),request.args.get('q',''),request.args.get('region',''),request.args.get('developer',''),request.args.get('max_price'),request.args.get('offset',0),request.args.get('limit',24))
  from offplan_assets import replace_urls
  data,_=replace_urls(organization(),data)
  return core.success_response(data)
 except (ValueError,TypeError):return core.error_response('قيم البحث غير صالحة',400)
 except Exception:return core.error_response('تعذر قراءة كتالوج المشاريع',503)

@bp.route('/api/offplan/catalog/status',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_status():
 try:return core.success_response(catalog.overview(organization()))
 except Exception:return core.error_response('تعذر قراءة حالة تحديث المشاريع',503)

@bp.route('/api/offplan/catalog/<project_id>',methods=['GET'])
@check_role(['owner','admin','manager','sales_agent'])
def catalogue_detail(project_id):
 try:
  row=catalog.details(organization(),project_id)
  if row:
   from offplan_assets import replace_urls,source_urls,signed_url
   with catalog.connection() as conn,conn.cursor() as q:
    q.execute("SELECT source_url,asset_key,text_status FROM offplan_catalog_assets WHERE organization_id=%s AND mime='application/pdf' AND source_url=ANY(%s)",(organization(),source_urls(row)))
    row['document_translations']=[{'source_url':r[0],'status':r[2] or 'pending','arabic_url':signed_url(organization(),r[1])+'&format=arabic' if r[2]=='translated' else None} for r in q.fetchall()]
   row,archive=replace_urls(organization(),row);row['local_archive']=archive
  return core.success_response({'project':row}) if row else core.error_response('المشروع غير موجود',404)
 except Exception:return core.error_response('تعذر قراءة تفاصيل المشروع',503)

@bp.route('/api/offplan/catalog-assets/<uuid:org>/<key>',methods=['GET'])
def catalogue_asset(org,key):
 from offplan_assets import verify_signature,path
 if not verify_signature(str(org),key,request.args.get('expires'),request.args.get('signature')):return core.error_response('رابط الملف غير صالح أو منتهي',403)
 with catalog.connection() as conn,conn.cursor() as q:
  q.execute("SELECT mime,arabic_text,text_status FROM offplan_catalog_assets WHERE organization_id=%s AND asset_key=%s AND status='ready'",(str(org),key));row=q.fetchone()
 if not row or not path(org,key).is_file():return core.error_response('النسخة المحلية غير موجودة',404)
 kind=row[0];inline=kind in ('image/jpeg','image/png','image/webp','image/gif','application/pdf','video/mp4')
 if request.args.get('format')=='arabic':
  if row[2]!='translated':return core.error_response('ترجمة المستند غير جاهزة',404)
  response=Response(row[1],content_type='text/plain; charset=utf-8')
  response.headers['Content-Disposition']='attachment; filename="document-ar.txt"'
 else:response=send_file(path(org,key),mimetype=kind,as_attachment=not inline,download_name=key,conditional=True)
 response.headers.update({'X-Content-Type-Options':'nosniff','Cache-Control':'private, max-age=3600','Content-Security-Policy':"sandbox; default-src 'none'"})
 return response
