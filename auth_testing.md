# Auth testing playbook (Fieldwork)

## Password (JWT) auth
```
curl -c cookies.txt -X POST $API/api/auth/login -H "Content-Type: application/json" -d '{"email":"admin@fieldwork.co","password":"Fieldwork-Admin-2026"}'
curl -b cookies.txt $API/api/auth/me
```
Or use the `access_token` from the login body as `Authorization: Bearer <token>`.
Check that bcrypt hashes start with `$2b$` and that unique indexes exist on users.email.

## Sign-in
Email + password only (Google sign-in removed). Legacy accounts without a password get one via admin → client detail → "Set temporary password" (POST /api/admin/clients/{cid}/password).

## Clean up
mongosh --eval "use('test_database'); db.users.deleteMany({email: /test\.user\./}); db.login_attempts.deleteMany({});"
