# Peer Tutoring Matching and Hours Log
Matches students with peer tutors and records service hours.

**Live URL:** https://peer-tutoring-hours-log.onrender.com/

> The free host sleeps when nobody uses it, so the first visit can take about a minute.

## Current status

| Part | Status |
| --- | --- |
| Backend: REST API, login and roles, database, sample data | Live |
| Architecture page: [/architecture](https://peer-tutoring-hours-log.onrender.com/architecture) | Live |
| Login page, dashboards and forms (Member 3) | Not built yet; the home page is a placeholder |
| Pipeline, matching and Pipeline page (Member 1) | Temporary versions; real ones in progress |
| Holiday check with Nager.Date (Member 3) | Temporary fixed list; real one in progress |

There is **no login page yet**, but the backend login works. Log in through the API with a REST client (Postman, Thunder Client) or `curl`:

```bash
# Log in and save the login cookie
curl -c cookies.txt -H "Content-Type: application/json" \
     -d '{"username": "coordinator1", "password": "PeerTutoring#2026"}' \
     https://peer-tutoring-hours-log.onrender.com/api/login

# Use the cookie on a protected endpoint
curl -b cookies.txt https://peer-tutoring-hours-log.onrender.com/api/users
```

## Test logins

Log in with the **username** (not the email). Demo-only password for every sample account: `PeerTutoring#2026`.

| Role | Username |
| --- | --- |
| Coordinator | `coordinator1` |
| Tutor | `tutor1` |
| Tutee | `tutee1` |

Any number from 1 to 20 works (for example `tutor7`). All data is made up. The sample data is reloaded whenever the free host restarts, so changes made during a demo do not last.

The full API, installation steps, environment variables and deployment notes are in [docs/README-member2.md](docs/README-member2.md) until the complete README is assembled.

## Team

| Member | GitHub | Role |
| --- | --- | --- |
| Name | @KhurtSC | Pipeline and Matching |
| Name | @username | Backend, Data and Deployment |
| Name | @username | Pages, Sessions and Reports |
