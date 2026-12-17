# WarrantySafe

Digital Warranty and Repair Tracking System built with Python, Django, SQLite, HTML5, CSS3, Bootstrap 5, and JavaScript.

## Project Structure

- `frontend/` — Django server-rendered HTML templates (`templates/`) and static assets (`static/css/`, `static/js/`, `static/images/`).
- `backend/` — Django project configuration (`config/`), management entry point (`manage.py`), and applications (`accounts/`, `products/`, `services/`, `claims/`).

## Local Setup & Run Instructions

1. Create and activate a Python virtual environment (optional if Django and Pillow are already installed):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Run database migrations:
   ```powershell
   cd backend
   python manage.py migrate
   ```
4. Start the Django development server:
   ```powershell
   python manage.py runserver
   ```
5. Open `http://127.0.0.1:8000/` in your browser.
