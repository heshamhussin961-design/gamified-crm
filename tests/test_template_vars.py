"""Tests for message-template variable substitution (_render_template_vars)."""


def test_replaces_name_and_phone(fake_supabase):
    import app
    lead = {'name': 'Ahmed', 'phone': '0501234567', 'project_id': None}
    out = app._render_template_vars('مرحبا {{name}} رقمك {{phone}}', lead)
    assert 'Ahmed' in out
    assert '0501234567' in out
    assert '{{' not in out


def test_name_falls_back_when_missing(fake_supabase):
    import app
    lead = {'name': None, 'phone': None, 'project_id': None}
    out = app._render_template_vars('أهلا {{name}}', lead)
    assert 'عميلنا الكريم' in out


def test_replaces_project_from_db(fake_supabase):
    import app
    fake_supabase.set_table_default('projects', {'name': 'Samana'})
    lead = {'name': 'Sara', 'project_id': 'proj-1'}
    out = app._render_template_vars('عرض في {{project}}', lead)
    assert 'Samana' in out
    assert '{{project}}' not in out


def test_project_fallback_when_no_project_id(fake_supabase):
    import app
    lead = {'name': 'Sara', 'project_id': None}
    out = app._render_template_vars('عرض في {{project}}', lead)
    assert 'مشروعنا' in out


def test_empty_text_is_safe(fake_supabase):
    import app
    assert app._render_template_vars('', {'name': 'x'}) == ''
    assert app._render_template_vars(None, {'name': 'x'}) is None
