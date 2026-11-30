# ValetIQ Local Development Launcher (Backend + Admin Dashboard)
Write-Host "Starting ValetIQ Backend & Customer Web App on http://localhost:8000 ..." -ForegroundColor Green
Push-Location backend
python -m app.database.seed
Start-Process -NoNewWindow python -m "uvicorn app.main:app --host 0.0.0.0 --port 8000"
Pop-Location

Write-Host "Starting ValetIQ Admin Dashboard on http://localhost:5173 ..." -ForegroundColor Cyan
Push-Location frontend/admin_dashboard
npm run dev
Pop-Location
