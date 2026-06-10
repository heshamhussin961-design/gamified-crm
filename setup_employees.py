"""
setup_employees.py — إنشاء حسابات الموظفين لـ AlSaeb CRM
يُشغَّل مرة واحدة بعد تفعيل المشروع:
    python setup_employees.py
متطلبات: .env يحتوي على SUPABASE_URL و SUPABASE_SERVICE_KEY
اختياري في .env:
    EMPLOYEE_DEFAULT_PASSWORD  — باسورد الموظفين (إن لم يُحدَّد يُولَّد عشوائياً)
    ADMIN_DEFAULT_PASSWORD     — باسورد المدير عام (إن لم يُحدَّد يُولَّد عشوائياً)
"""

import os
import secrets
import string
import sys

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    print("❌ خطأ: SUPABASE_URL أو SUPABASE_SERVICE_KEY غير موجودين في .env")
    sys.exit(1)

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def _gen_password(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.isupper() for c in pwd)
                and any(c.islower() for c in pwd)
                and any(c.isdigit() for c in pwd)):
            return pwd


# الباسوردات تُقرأ من .env أو تُولَّد عشوائياً
_EMPLOYEE_PASSWORD = os.getenv("EMPLOYEE_DEFAULT_PASSWORD") or _gen_password()
_ADMIN_PASSWORD = os.getenv("ADMIN_DEFAULT_PASSWORD") or _gen_password()

# ========== بيانات الموظفين ==========
EMPLOYEES = [
    # ===== صاحب الشركة =====
    {
        "full_name": "Omar Al Saeb",
        "email": "omar@al-saeb-crm.online",
        "password": _ADMIN_PASSWORD,
        "whatsapp": "",
        "role": "admin",
        "title": "مدير عام",
    },
    # ===== الموظفين =====
    {
        "full_name": "Amira Elshenawy",
        "email": "amira@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971522870709",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Walid",
        "email": "walid@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971529115212",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Mohamed Elsayed",
        "email": "mohamed@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971504113095",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Shoaib AbdAllah",
        "email": "shoaib@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971569302913",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Abo Adham",
        "email": "adham@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971502245051",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Naief Alagha",
        "email": "naief@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971505034523",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Noura",
        "email": "noura@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971588259170",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Motaz",
        "email": "motaz@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971528581000",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Jeja",
        "email": "jeja@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971555707496",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Lassaad Kammoun",
        "email": "lassaad@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971569696060",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
    {
        "full_name": "Mazen",
        "email": "mazen@al-saeb-crm.online",
        "password": _EMPLOYEE_PASSWORD,
        "whatsapp": "+971555622909",
        "role": "sales_agent",
        "title": "موظف مبيعات",
    },
]


def create_employee(emp: dict) -> bool:
    email = emp["email"]
    full_name = emp["full_name"]
    print(f"\n→ إنشاء حساب: {full_name} ({email})")

    # 1. إنشاء مستخدم في Supabase Auth
    try:
        auth_res = supabase.auth.admin.create_user({
            "email": email,
            "password": emp["password"],
            "email_confirm": True,
            "user_metadata": {
                "full_name": full_name,
                "role": emp["role"],
            },
        })
        user_id = auth_res.user.id
        print(f"   ✓ Auth user created — ID: {user_id}")
    except Exception as e:
        err = str(e)
        if "already been registered" in err or "already exists" in err or "duplicate" in err.lower():
            print("   ⚠ Auth user موجود بالفعل، جاري تخطيه...")
            try:
                existing = supabase.auth.admin.list_users()
                user_id = next(
                    (u.id for u in existing if u.email == email), None
                )
                if not user_id:
                    print("   ✗ لم يُعثر على الـ ID، تخطي الحساب.")
                    return False
                print(f"   ✓ وُجد ID الموجود: {user_id}")
            except Exception as e2:
                print(f"   ✗ فشل جلب المستخدمين: {e2}")
                return False
        else:
            print(f"   ✗ فشل إنشاء Auth user: {e}")
            return False

    # 2. إدراج/تحديث سجل الموظف في جدول employees
    try:
        emp_data = {
            "id": user_id,
            "email": email,
            "full_name": full_name,
            "role": emp["role"],
            "title": emp["title"],
            "level": 1,
            "total_xp": 0,
            "current_xp": 0,
            "syb_coins": 0,
            "total_deals": 0,
            "total_leads": 0,
            "total_messages": 0,
            "total_calls": 0,
            "avatar_color": "#00e5ff",
            "stamina": 100,
            "max_stamina": 100,
            "status": "working",
            "is_active": True,
            "is_locked": False,
        }
        if emp.get("whatsapp"):
            emp_data["whatsapp"] = emp["whatsapp"]

        supabase.table("employees").upsert(emp_data, on_conflict="id").execute()
        print("   ✓ سجل الموظف أُنشئ في قاعدة البيانات")
        return True
    except Exception as e:
        print(f"   ✗ فشل إنشاء سجل الموظف: {e}")
        return False


def main():
    print("=" * 60)
    print("  إنشاء حسابات موظفي AlSaeb CRM")
    print("=" * 60)

    success, failed = 0, 0
    results = []

    for emp in EMPLOYEES:
        ok = create_employee(emp)
        if ok:
            success += 1
            results.append(("✓", emp["full_name"], emp["email"], emp["password"]))
        else:
            failed += 1
            results.append(("✗", emp["full_name"], emp["email"], "—"))

    print("\n" + "=" * 60)
    print(f"  النتيجة: {success} نجح | {failed} فشل")
    print("=" * 60)
    print("\n  ملخص بيانات تسجيل الدخول:")
    print(f"  {'الاسم':<22} {'البريد الإلكتروني':<35} {'الباسورد'}")
    print("  " + "-" * 75)
    for status, name, email, pwd in results:
        print(f"  {status} {name:<20} {email:<35} {pwd}")

    print("\n  ⚠ تذكير: اطلب من الموظفين تغيير باسورداتهم بعد أول تسجيل دخول.")
    print("=" * 60)


if __name__ == "__main__":
    main()
