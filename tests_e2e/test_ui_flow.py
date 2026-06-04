import pytest
import threading
import time
import socket
from app import app
from playwright.sync_api import sync_playwright

def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('', 0))
    port = s.getsockname()[1]
    s.close()
    return port

@pytest.fixture(scope="module", autouse=True)
def server():
    port = get_free_port()
    # Disable logs to keep test output clean
    import logging
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    
    # Run server in daemon thread
    thread = threading.Thread(target=app.run, kwargs={"port": port, "use_reloader": False, "debug": False}, daemon=True)
    thread.start()
    
    # Wait for server to start
    time.sleep(1.5)
    yield f"http://127.0.0.1:{port}"

def test_landing_page(server):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(server)
        
        # Verify title
        assert "AL SAEB" in page.title()
        
        # Verify landing links are present
        assert page.locator("a[href='/admin']").is_visible()
        assert page.locator("a[href='/agent']").is_visible()
        assert page.locator("a[href='/game3d']").is_visible()
        assert page.locator("a[href='/map']").is_visible()
        
        browser.close()

def test_pages_load(server):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        # Admin Panel
        page.goto(f"{server}/admin")
        assert "الإدارة" in page.title() or "AL SAEB" in page.title()
        assert page.locator("#login-view").is_visible()
        
        # Agent App
        page.goto(f"{server}/agent")
        assert page.locator("#login-view").is_visible()
        
        # 3D World (world.html)
        page.goto(f"{server}/game3d")
        # Accessing /game3d redirects unauthenticated users to the /agent login view, so wait for it
        page.wait_for_selector("#login-view")
        assert "AL SAEB" in page.title()
        
        # Map
        page.goto(f"{server}/map")
        assert "النجاح" in page.title() or "AL SAEB" in page.title()
        
        browser.close()

def test_language_toggle(server):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(f"{server}/agent")
        
        # Default direction should be rtl (Arabic)
        html_dir = page.locator("html").get_attribute("dir")
        assert html_dir == "rtl"
        
        # Verify translation functionality
        login_label = page.locator("#login-form button[type='submit']").inner_text()
        assert "دخول" in login_label or "تسجيل" in login_label
        
        browser.close()
