import sys, shutil, datetime

ts = datetime.datetime.now().strftime("%s")

APP = "/root/gamified-crm/app.py"
app_src = open(APP, encoding="utf-8").read()
app_changes = 0

anchor = """    except Exception as e:
        return error_response(f'\u062e\u0637\u0623: {str(e)}', 500)


def scrape_listing_from_url(url):"""

delete_endpoint = """    except Exception as e:
        return error_response(f'\u062e\u0637\u0623: {str(e)}', 500)


@app.route('/api/listings/<listing_id>', methods=['DELETE'])
@check_role(['admin', 'manager'])
@audit_log('delete_listing', 'listing_id')
def delete_listing(listing_id):
    try:
        db.table('listings').delete().eq('id', listing_id).execute()
        return success_response({'deleted': listing_id}, '\u062a\u0645 \u062d\u0630\u0641 \u0627\u0644\u0639\u0642\u0627\u0631')
    except Exception as e:
        return error_response(f'\u062e\u0637\u0623 \u0641\u064a \u0627\u0644\u062d\u0630\u0641: {str(e)}', 500)


@app.route('/api/listings/bulk-delete', methods=['POST'])
@check_role(['admin', 'manager'])
@audit_log('bulk_delete_listings', 'listing_id')
def bulk_delete_listings():
    try:
        body = request.get_json()
        ids = body.get('ids', [])
        if not ids:
            return error_response('\u0644\u0645 \u064a\u062a\u0645 \u062a\u062d\u062f\u064a\u062f \u0639\u0642\u0627\u0631\u0627\u062a', 400)
        for lid in ids:
            db.table('listings').delete().eq('id', lid).execute()
        return success_response({'deleted': len(ids)}, f'\u062a\u0645 \u062d\u0630\u0641 {len(ids)} \u0639\u0642\u0627\u0631')
    except Exception as e:
        return error_response(f'\u062e\u0637\u0623 \u0641\u064a \u0627\u0644\u062d\u0630\u0641: {str(e)}', 500)


def scrape_listing_from_url(url):"""

if anchor in app_src:
    app_src = app_src.replace(anchor, delete_endpoint, 1)
    app_changes += 1
    print(">> app.py: DELETE + bulk-delete endpoints added")
else:
    print("!! app.py: anchor not found")

if app_changes:
    shutil.copy(APP, APP + ".bak_crud_" + ts)
    open(APP, "w", encoding="utf-8").write(app_src)
    print(f">> app.py saved")

HTML = "/root/gamified-crm/templates/admin.html"
src = open(HTML, encoding="utf-8").read()
changes = 0

# Add CRUD functions before loadListings
new_functions = """
// ========== LISTING CRUD FUNCTIONS ==========
let _selectedListings = new Set();

function toggleListingSelect(id, checked) {
  if (checked) _selectedListings.add(id);
  else _selectedListings.delete(id);
  renderListingsTable(window._listingsCache || []);
  renderListingsGrid(window._listingsCache || []);
}

function selectAllListings(checked) {
  _selectedListings.clear();
  if (checked) (window._listingsCache || []).forEach(l => _selectedListings.add(l.id));
  renderListingsTable(window._listingsCache || []);
  renderListingsGrid(window._listingsCache || []);
}

function updateBulkBar() {
  let bar = document.getElementById('listings-bulk-bar');
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'listings-bulk-bar';
    bar.style.cssText = 'position:fixed;bottom:0;left:0;right:0;z-index:999;background:var(--color-primary);color:#fff;padding:12px 24px;display:none;align-items:center;justify-content:space-between;font-family:Cairo,sans-serif;box-shadow:0 -4px 20px rgba(0,0,0,0.3);';
    document.body.appendChild(bar);
  }
  const count = _selectedListings.size;
  if (count === 0) { bar.style.display = 'none'; return; }
  bar.style.display = 'flex';
  bar.innerHTML = '<div style="display:flex;align-items:center;gap:12px;"><span style="font-weight:700;font-size:16px;">' + count + ' \\u0639\\u0642\\u0627\\u0631 \\u0645\\u062d\\u062f\\u062f</span><button onclick="selectAllListings(false)" style="background:rgba(255,255,255,0.2);border:none;color:#fff;padding:6px 16px;border-radius:8px;cursor:pointer;font-family:inherit;">\\u0625\\u0644\\u063a\\u0627\\u0621</button></div><button onclick="bulkDeleteListings()" style="background:#ef4444;border:none;color:#fff;padding:8px 24px;border-radius:8px;cursor:pointer;font-weight:700;font-family:inherit;font-size:14px;">\\u{1f5d1}\\ufe0f \\u062d\\u0630\\u0641 ' + count + ' \\u0639\\u0642\\u0627\\u0631</button>';
}

async function deleteListing(id) {
  const l = (window._listingsCache || []).find(x => String(x.id) === String(id));
  if (!confirm('\\u062d\\u0630\\u0641 \\u0627\\u0644\\u0639\\u0642\\u0627\\u0631: ' + (l ? l.title : id) + '?')) return;
  try {
    await api('/api/listings/' + id, { method: 'DELETE' });
    toast('\\u062a\\u0645 \\u0627\\u0644\\u062d\\u0630\\u0641', 'ok');
    _selectedListings.delete(id);
    loadListings();
  } catch(e) { toast(e.message, 'error'); }
}

async function bulkDeleteListings() {
  const ids = Array.from(_selectedListings);
  if (!ids.length) return;
  if (!confirm('\\u062d\\u0630\\u0641 ' + ids.length + ' \\u0639\\u0642\\u0627\\u0631?')) return;
  try {
    await api('/api/listings/bulk-delete', { method: 'POST', body: { ids } });
    toast('\\u062a\\u0645 \\u062d\\u0630\\u0641 ' + ids.length + ' \\u0639\\u0642\\u0627\\u0631', 'ok');
    _selectedListings.clear();
    loadListings();
  } catch(e) { toast(e.message, 'error'); }
}

function viewListing(id) {
  const l = (window._listingsCache || []).find(x => String(x.id) === String(id));
  if (!l) { toast('\\u062a\\u0639\\u0630\\u0651\\u0631 \\u062a\\u062d\\u0645\\u064a\\u0644 \\u0627\\u0644\\u0628\\u064a\\u0627\\u0646\\u0627\\u062a', 'error'); return; }
  const typeLabel = l.listing_type === 'sale' ? '\\u0628\\u064a\\u0639' : '\\u0625\\u064a\\u062c\\u0627\\u0631';
  const specs = [
    l.bedrooms ? '\\u{1f6cf}\\ufe0f \\u063a\\u0631\\u0641: ' + l.bedrooms : '',
    l.bathrooms ? '\\u{1f6c1} \\u062d\\u0645\\u0627\\u0645: ' + l.bathrooms : '',
    l.area_sqft ? '\\u{1f4d0} ' + Number(l.area_sqft).toLocaleString() + ' sqft' : '',
    l.building_name ? '\\u{1f3e2} ' + l.building_name : '',
    l.permit_number ? '\\u{1f4c4} \\u062a\\u0635\\u0631\\u064a\\u062d: ' + l.permit_number : '',
    l.owners?.name ? '\\u{1f464} \\u0627\\u0644\\u0645\\u0627\\u0644\\u0643: ' + l.owners.name : '',
    l.agents?.full_name ? '\\u{1f464} \\u0627\\u0644\\u0648\\u0643\\u064a\\u0644: ' + l.agents.full_name : '',
  ].filter(Boolean).join('<br>');
  const imgs = Array.isArray(l.images) && l.images.length ? l.images.map(u => '<img src="' + u + '" style="width:100%;max-height:200px;object-fit:cover;border-radius:8px;margin-bottom:8px" onerror="this.style.display=\\'none\\'">').join('') : '';
  const m = document.createElement('div');
  m.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.6);display:flex;align-items:center;justify-content:center;z-index:999;';
  m.onclick = e => { if (e.target === m) m.remove(); };
  m.innerHTML = '<div style="background:var(--color-card);border-radius:16px;max-width:520px;width:92%;max-height:85vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.5);font-family:Cairo,sans-serif;">' +
    (imgs ? '<div style="border-radius:16px 16px 0 0;overflow:hidden">' + imgs + '</div>' : '') +
    '<div style="padding:24px;">' +
    '<div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;"><span class="badge badge-primary">' + typeLabel + '</span><span class="badge ' + (LISTING_STATUS_BADGE[l.status]||'badge-muted') + '">' + (LISTING_STATUS_LABELS[l.status]||l.status||'') + '</span>' + (l.reference_number ? '<span style="font-size:11px;color:var(--color-text-dim);font-family:var(--font-mono)">REF: ' + l.reference_number + '</span>' : '') + '</div>' +
    '<h2 style="font-size:22px;font-weight:800;color:var(--color-text);margin:0 0 8px;">' + (l.title||'\\u2014') + '</h2>' +
    (l.location ? '<div style="font-size:14px;color:var(--color-text-muted);margin-bottom:12px;">\\u{1f4cd} ' + l.location + '</div>' : '') +
    '<div style="font-family:var(--font-mono);color:var(--color-primary);font-weight:800;font-size:24px;margin-bottom:16px;">' + Number(l.price||0).toLocaleString() + ' <span style="font-size:14px;color:var(--color-text-muted);">AED</span></div>' +
    (specs ? '<div style="line-height:2.2;font-size:14px;color:var(--color-text);margin-bottom:16px;">' + specs + '</div>' : '') +
    (l.description ? '<div style="font-size:13px;color:var(--color-text-muted);background:var(--color-surface);padding:12px;border-radius:8px;line-height:1.8;margin-bottom:16px;">' + l.description + '</div>' : '') +
    (l.features && l.features.length ? '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:16px;">' + l.features.map(f => '<span style="background:var(--color-primary-soft);color:var(--color-primary);padding:4px 10px;border-radius:20px;font-size:12px;font-weight:600;">' + f + '</span>').join('') + '</div>' : '') +
    '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
    '<button onclick="editListing(\\'' + l.id + '\\');this.closest(\\'[style*=position]\\').remove()" class="btn btn-primary btn-sm">\\u270f\\ufe0f \\u062a\\u0639\\u062f\\u064a\\u0644</button>' +
    '<button onclick="deleteListing(\\'' + l.id + '\\');this.closest(\\'[style*=position]\\').remove()" class="btn btn-sm" style="color:var(--color-danger);border:1px solid var(--color-danger);">\\u{1f5d1}\\ufe0f \\u062d\\u0630\\u0641</button>' +
    '<button onclick="this.closest(\\'[style*=position]\\').remove()" class="btn btn-ghost btn-sm">\\u0625\\u063a\\u0644\\u0627\\u0642</button>' +
    '</div></div></div>';
  document.body.appendChild(m);
}

"""

anchor_load = "async function loadListings() {"
if anchor_load in src and '_selectedListings' not in src:
    idx = src.index(anchor_load)
    src = src[:idx] + new_functions + src[idx:]
    changes += 1
    print(">> html: CRUD functions added")
else:
    print("!! html: functions " + ("already exist" if '_selectedListings' in src else "anchor not found"))

# Reset selection on load
old_cache = "    window._listingsCache = listings;"
new_cache = "    window._listingsCache = listings;\n    _selectedListings.clear();"
if old_cache in src and '_selectedListings.clear' not in src:
    src = src.replace(old_cache, new_cache, 1)
    changes += 1
    print(">> html: selection reset added")

# Replace grid card onclick to use viewListing + add checkbox + delete
old_card_start = '<div class="card-v2" onclick="editListing(\'${l.id}\')" style="cursor: pointer; overflow: hidden; display: flex; flex-direction: column;">'
new_card_start = '<div class="card-v2" style="cursor: pointer; overflow: hidden; display: flex; flex-direction: column; position: relative; ${isSelected ? \\'outline: 2px solid var(--color-primary);\\' : \\'\\'}">'
# We need to also add isSelected variable in the map
old_grid_map = "  grid.innerHTML = listings.map(l => {\n    const icon = PROPERTY_TYPE_ICON[l.property_type]"
new_grid_map = "  grid.innerHTML = listings.map(l => {\n    const isSelected = _selectedListings.has(l.id);\n    const icon = PROPERTY_TYPE_ICON[l.property_type]"
if old_grid_map in src:
    src = src.replace(old_grid_map, new_grid_map, 1)
    changes += 1
    print(">> html: isSelected var added to grid")

if old_card_start in src:
    src = src.replace(old_card_start, new_card_start, 1)
    changes += 1
    print(">> html: card onclick changed")

# Add checkbox + delete btn + action bar to card
old_icon_line = """        ${icon}
        <span class="badge ${statusBadge}" style="position: absolute; top: 12px; inset-inline-end: 12px;">${statusLabel}</span>
        <span class="badge badge-primary" style="position: absolute; top: 12px; inset-inline-start: 12px;">${listingType}</span>
      </div>
      <!-- Body -->
      <div style="padding: var(--space-4); flex: 1; display: flex; flex-direction: column; gap: var(--space-2);">"""

new_icon_line = """        ${icon}
        <span class="badge ${statusBadge}" style="position: absolute; bottom: 8px; inset-inline-end: 12px;">${statusLabel}</span>
        <span class="badge badge-primary" style="position: absolute; bottom: 8px; inset-inline-start: 12px;">${listingType}</span>
      </div>
      <!-- Checkbox + Delete -->
      <label style="position:absolute;top:8px;z-index:10;inset-inline-start:8px;cursor:pointer" onclick="event.stopPropagation()"><input type="checkbox" \${isSelected?'checked':''} onchange="toggleListingSelect('\${l.id}',this.checked)" style="width:18px;height:18px;accent-color:var(--color-primary);cursor:pointer"></label>
      <button onclick="event.stopPropagation();deleteListing('\${l.id}')" style="position:absolute;top:8px;inset-inline-end:8px;z-index:10;background:rgba(0,0,0,0.5);border:none;border-radius:50%;width:28px;height:28px;cursor:pointer;color:#ef4444;font-size:14px;display:flex;align-items:center;justify-content:center" title="\\u062d\\u0630\\u0641">\\u{1f5d1}\\ufe0f</button>
      <!-- Body -->
      <div onclick="viewListing('\${l.id}')" style="padding: var(--space-4); flex: 1; display: flex; flex-direction: column; gap: var(--space-2);">"""

if old_icon_line in src:
    src = src.replace(old_icon_line, new_icon_line, 1)
    changes += 1
    print(">> html: checkbox+delete+viewListing on card body")

# Add action bar before card closing
old_card_end = """        <div style="margin-top: auto; padding-top: var(--space-3); border-top: 1px solid var(--color-divider); display: flex; align-items: center; justify-content: space-between; font-size: var(--fs-xs);">
          <span style="color: var(--color-text-muted);">\u{1f464} ${l.owners?.name || '\u2014'}</span>
          <span style="color: var(--color-text-dim);">${l.agents?.full_name || '\u063a\u064a\u0631 \u0645\u0633\u0646\u062f'}</span>
        </div>
      </div>
    </div>`;"""

new_card_end = """        <div style="margin-top: auto; padding-top: var(--space-3); border-top: 1px solid var(--color-divider); display: flex; align-items: center; justify-content: space-between; font-size: var(--fs-xs);">
          <span style="color: var(--color-text-muted);">\\u{1f464} \${l.owners?.name || '\\u2014'}</span>
          <span style="color: var(--color-text-dim);">\${l.agents?.full_name || '\\u063a\\u064a\\u0631 \\u0645\\u0633\\u0646\\u062f'}</span>
        </div>
      </div>
      <div onclick="event.stopPropagation()" style="padding:8px var(--space-4);border-top:1px solid var(--color-divider);display:flex;gap:8px;justify-content:flex-end">
        <button onclick="viewListing('\${l.id}')" class="btn btn-ghost btn-sm">\\u{1f441}\\ufe0f</button>
        <button onclick="editListing('\${l.id}')" class="btn btn-ghost btn-sm">\\u270f\\ufe0f</button>
        <button onclick="deleteListing('\${l.id}')" class="btn btn-ghost btn-sm" style="color:var(--color-danger)">\\u{1f5d1}\\ufe0f</button>
      </div>
    </div>`;"""

if old_card_end in src:
    src = src.replace(old_card_end, new_card_end, 1)
    changes += 1
    print(">> html: action bar added to card")

# Add updateBulkBar call to grid render
old_grid_end = "  }).join('');\n}"
if old_grid_end in src and 'updateBulkBar' not in src.split('renderListingsGrid')[1].split('function ')[0]:
    # Find the one inside renderListingsGrid
    grid_fn_start = src.index('function renderListingsGrid')
    grid_fn_area = src[grid_fn_start:grid_fn_start+5000]
    end_pos = grid_fn_area.index("  }).join('');\n}")
    insert_at = grid_fn_start + end_pos + len("  }).join('');\n}")
    src = src[:insert_at-1] + "\n  updateBulkBar();\n}" + src[insert_at+1:]
    changes += 1
    print(">> html: updateBulkBar added to grid render")

# Patch table: add checkbox column + view/delete buttons
old_table_row = """  body.innerHTML = listings.map(l => `
    <tr>
      <td><div style="font-weight: var(--fw-semibold);">${l.title}</div><div style="font-size: 11px; color: var(--color-text-dim); font-family: var(--font-mono);">${l.reference_number || ''}</div></td>"""

new_table_row = """  body.innerHTML = listings.map(l => {
    const isSelected = _selectedListings.has(l.id);
    return `
    <tr style="cursor:pointer;\${isSelected?'background:var(--color-primary-soft);':''}" onclick="viewListing('\${l.id}')">
      <td onclick="event.stopPropagation()"><input type="checkbox" \${isSelected?'checked':''} onchange="toggleListingSelect('\${l.id}',this.checked)" style="width:16px;height:16px;accent-color:var(--color-primary);cursor:pointer"></td>
      <td><div style="font-weight: var(--fw-semibold);">\${l.title}</div><div style="font-size: 11px; color: var(--color-text-dim); font-family: var(--font-mono);">\${l.reference_number || ''}</div></td>"""

if old_table_row in src:
    src = src.replace(old_table_row, new_table_row, 1)
    changes += 1
    print(">> html: table row checkbox + click-to-view")

# Replace table action column
old_table_action = """      <td><button onclick="editListing('${l.id}')" class="btn btn-ghost btn-sm" title="\u062a\u0639\u062f\u064a\u0644">\u270f\ufe0f</button></td>
    </tr>`).join('');"""

new_table_action = """      <td onclick="event.stopPropagation()" style="display:flex;gap:4px"><button onclick="viewListing('\${l.id}')" class="btn btn-ghost btn-sm">\\u{1f441}\\ufe0f</button><button onclick="editListing('\${l.id}')" class="btn btn-ghost btn-sm">\\u270f\\ufe0f</button><button onclick="deleteListing('\${l.id}')" class="btn btn-ghost btn-sm" style="color:var(--color-danger)">\\u{1f5d1}\\ufe0f</button></td>
    </tr>`}).join('');
  updateBulkBar();"""

if old_table_action in src:
    src = src.replace(old_table_action, new_table_action, 1)
    changes += 1
    print(">> html: table action buttons replaced")

if changes > 0:
    bak = HTML + ".bak_crud_" + ts
    shutil.copy(HTML, bak)
    open(HTML, "w", encoding="utf-8").write(src)
    print(f"\n>> SAVED ({changes} changes). Backup: {bak}")
else:
    print("\n!! NO CHANGES")

print(f"\nTotal: app.py={app_changes}, admin.html={changes}")
