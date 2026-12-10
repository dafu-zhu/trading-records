document.getElementById('login').addEventListener('submit', async e => {
  e.preventDefault()
  const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password: document.getElementById('password').value }) })
  if (r.ok) location = '/'
  else document.getElementById('error').textContent = (await r.json().catch(() => ({}))).error || 'Could not sign in.'
})
