# Auth testing playbook (Fieldwork)

## Password (JWT) auth
```
curl -c cookies.txt -X POST $API/api/auth/login -H "Content-Type: application/json" -d '{"email":"admin@fieldwork.co","password":"Fieldwork-Admin-2026"}'
curl -b cookies.txt $API/api/auth/me
```
Or use the `access_token` from the login body as `Authorization: Bearer <token>`.
Check that bcrypt hashes start with `$2b$` and that unique indexes exist on users.email and user_sessions.session_token.

## Emergent Google auth (session-based)
Users: `_id` is a string like `user_xxxxxxxxxxxx`. Sessions live in `user_sessions` {session_token, user_id, expires_at, created_at}.
```
mongosh --eval "
use('test_database');
var uid='user_test'+Date.now(); var tok='test_session_'+Date.now();
db.users.insertOne({_id: uid, email: 'test.user.'+Date.now()+'@example.com', name:'Test User', company:'', role:'client', providers:['google'], created_at: new Date().toISOString()});
db.user_sessions.insertOne({user_id: uid, session_token: tok, expires_at: new Date(Date.now()+7*24*3600*1000), created_at: new Date()});
print(tok);"
curl -H "Authorization: Bearer <tok>" $API/api/auth/me
```
Browser: add cookie `session_token=<tok>` (domain = app host, path /, secure, httpOnly, sameSite Lax), then open /portal.
The full Google round trip needs a human.

## Clean up
mongosh --eval "use('test_database'); db.users.deleteMany({email: /test\.user\./}); db.user_sessions.deleteMany({session_token: /test_session/}); db.login_attempts.deleteMany({});"
