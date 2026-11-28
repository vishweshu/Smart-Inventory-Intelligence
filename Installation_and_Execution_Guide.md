# Installation & Execution Guide
## Smart Inventory Intelligence (ClarityStock AI)

> **Verified Platforms:** Windows 10/11, macOS, Linux, Docker  
> **Prerequisites:** Python 3.10 or 3.11, Node.js 18+ (LTS), npm 9+

---

## 1. Quick-Start (1-Click for Windows)

If you are running on Windows, you can start both the backend and frontend simultaneously with a single double-click:
```cmd
LAUNCH_ALL.bat
```
* **FastAPI Backend:** [http://127.0.0.1:18421](http://127.0.0.1:18421)
* **Vite React Frontend:** [http://127.0.0.1:5179](http://127.0.0.1:5179)
* **API Documentation:** [http://127.0.0.1:18421/docs](http://127.0.0.1:18421/docs)

---

## 2. Step-by-Step Manual Setup

### Step A: Clone the Repository
```bash
git clone https://github.com/vishweshu/Smart-Inventory-Intelligence.git
cd "Smart-Inventory-Intelligence"
```

---

### Step B: Backend Setup (Python)

1. **Navigate to the backend directory:**
   ```bash
   cd backend
   ```

2. **Create and activate a virtual environment (Recommended):**
   ```bash
   # Windows PowerShell / CMD:
   python -m venv venv
   .\venv\Scripts\activate

   # macOS / Linux:
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install backend dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Initialize and start the server:**
   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 18421 --reload
   ```
   * The database tables and default demo records (`seed.py`) will automatically initialize in `backend/claritystock.db`.
   * Test the health check in your browser: `http://127.0.0.1:18421/health`

---

### Step C: Frontend Setup (React & Vite)

1. **Open a new terminal and navigate to the frontend directory:**
   ```bash
   cd frontend
   ```

2. **Install Node.js packages:**
   ```bash
   npm install
   ```

3. **Verify TypeScript compilation:**
   ```bash
   npx tsc --noEmit
   ```

4. **Start the local Vite development server:**
   ```bash
   npm run dev -- --host 127.0.0.1 --port 5179
   ```

5. **Open your browser:**
   Go to: **`http://127.0.0.1:5179`**

---

## 3. Docker Deployment (Optional)

If you have Docker Desktop installed, you can spin up the complete containerized stack using `docker-compose`:

```bash
docker-compose up --build
```
* Frontend runs on port `5179` (served via Nginx).
* Backend runs on port `18421`.

---

## 4. Default Demonstration Credentials

You do not need to memorize passwords. The login screen features a **1-Click Demo Login** for each persona:

| Persona | Email | Default Password | Access Level |
| :--- | :--- | :--- | :--- |
| **Inventory Planner** | `planner@claritystock.ai` | `demo123` | Full access to allocations, orders & simulations |
| **Procurement Specialist** | `procurement@claritystock.ai` | `demo123` | PO creation, approval, and supplier scorecards |
| **Warehouse Operator** | `warehouse@claritystock.ai` | `demo123` | Physical inventory counts & goods receipt |
| **Executive Viewer** | `executive@claritystock.ai` | `demo123` | Read-only executive dashboard and KPIs |

---

## 5. Troubleshooting & Common Fixes

### Issue 1: Port 18421 or 5179 is already in use
* **Symptom:** `Error: listen EADDRINUSE: address already in use 127.0.0.1:5179`
* **Fix (PowerShell):**
  ```powershell
  # Find and kill lingering process on port 18421:
  Get-NetTCPConnection -LocalPort 18421 | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
  # Find and kill lingering process on port 5179:
  Get-NetTCPConnection -LocalPort 5179 | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
  ```

### Issue 2: Resetting the database to fresh factory state
* If you want to wipe test transactions and restore the clean flagship demo scenario:
  ```bash
  cd backend
  # Delete the SQLite file:
  rm claritystock.db
  # Restart uvicorn - it will re-run seed.py automatically:
  python -m uvicorn app.main:app --host 127.0.0.1 --port 18421 --reload
  ```
