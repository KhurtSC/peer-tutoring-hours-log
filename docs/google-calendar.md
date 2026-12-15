# Google Calendar sync: setup

Each user can connect their own Google Calendar on the **Calendar** page. After that, booking,
editing, cancelling or deleting a session adds, updates or removes the event in the tutor's and
tutee's Google Calendars automatically (`services/google_sync.py`).

The feature stays switched off until `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are set. Until
then the Calendar page says "Not set up yet" and nothing is sent to Google.

## 1. Create the Google Cloud project (once, about 10 minutes)

1. Open <https://console.cloud.google.com/> and create a project, for example "Peer Tutoring".
2. **APIs & Services → Library**: search for **Google Calendar API** and press **Enable**.
3. **APIs & Services → OAuth consent screen** (called **Google Auth Platform** in newer consoles):
   - User type: **External**.
   - App name "Peer Tutoring", your support email, and the developer contact email.
   - Scopes: add `https://www.googleapis.com/auth/calendar.events` (only this one).
   - Test users: add the Google accounts that will try it (the team and the panel).
     While the app is in **Testing**, only these accounts can connect, and Google asks them to
     connect again after 7 days.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized redirect URIs, add both:
     - `http://127.0.0.1:5000/calendar/callback` (local)
     - `https://peer-tutoring-hours-log.onrender.com/calendar/callback` (live site)
   - Press **Create** and copy the **Client ID** and **Client secret**.

## 2. Add the keys

Never commit them.

- **Locally:** put them in `.env`:

  ```
  GOOGLE_CLIENT_ID=1234-abc.apps.googleusercontent.com
  GOOGLE_CLIENT_SECRET=GOCSPX-...
  ```

  Open the app at `http://127.0.0.1:5000` (not `localhost`), so the callback URL matches.

- **On Render:** service → **Environment** → add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and
  `GOOGLE_REDIRECT_URI=https://peer-tutoring-hours-log.onrender.com/calendar/callback`.
  The redirect URI must be set on Render because Render passes requests to the app over plain
  HTTP, so the address the app works out for itself would start with `http://` and Google would
  refuse it.

## 3. Try it

1. Log in (for example `tutor4`), open **Calendar**, press **Connect Google Calendar**.
2. Choose a test-user Google account and allow access.
3. Back in the app, the message says how many scheduled sessions were added.
4. Book, edit, cancel and delete a session: the event appears, changes and disappears in
   Google Calendar.

## The calendar on the request and booking forms

Tutees (request form) and tutors (Book a session / Edit session) pick a time on a week calendar (`static/slot_picker.js`) instead of
typing a date and two times: click a slot for one hour, or drag for a longer
time, then fine-tune with Earlier / Later / Shorter / Longer. The script only
fills in the form's normal `date`, `start_time` and `end_time` fields, so the
server checks the request with the same rules as before. Without JavaScript the
typed boxes are shown instead.

The calendar draws:

- green shading where a tutor has listed free time for the chosen subject,
- the tutee's own open requests,
- public holidays (`/calendar/holidays/<year>.json`, from the Nager.Date cache); those days cannot be picked,
- the tutee's own Google Calendar events, if they connected Google
  (`/calendar/busy.json`, read with the same `calendar.events` permission;
  events the app created for sessions are left out, and events marked "free" in Google are ignored).

On the booking form the tutor sees their own free times, their own sessions
(a clash is marked, because the server refuses it), the open requests (click
one to pick it; this fills in the tutee and time) and, for the chosen tutee,
the times they already have a session with another tutor (times only).

The tutor's **Free times** form uses the same calendar in a weekly mode:
Monday to Sunday with no dates (free times repeat every week). Picking a slot
fills in the Day, From and To boxes, and the tutor's other free times are drawn
on it. Past days can be picked on the dated calendars, with a warning, because
the app accepts past dates.

The Calendar page is not in the menu. Users reach it from the "Connect Google
Calendar" links on the calendars and on the Sessions page.

Google events are only read for the signed-in user and are never stored.

## How it behaves

| Situation | What happens |
| --- | --- |
| Google is down, slow (5-second timeout) or refuses a call | The session is still saved; the problem is logged. Press **Sync my sessions now** later. |
| An event was deleted by hand in Google Calendar | The next change to the session adds it again. |
| The user removed the app's access in their Google account | The next sync gets `invalid_grant` and the app disconnects that user. |
| The user presses **Disconnect** | The app asks Google to cancel the access and forgets the tokens. Events already added stay in the calendar. |
| Render restarts and the database is wiped | Connections are lost with the rest of the data; users connect again. |
| The request calendar cannot read Google | The week still shows; the top line says Google Calendar could not be read. |
| An event is edited in Google Calendar | The app does not see it. The app's own session is what counts for clashes and hours. |

## Security notes

- Only the `calendar.events` permission is asked for: the app can add and change events, not
  read email or other Google data.
- The `state` value in the Google link is checked on return, so a forged link cannot connect
  someone else's calendar to an account.
- Refresh tokens are stored in the SQLite database (`google_tokens`), not encrypted. Anyone
  with the database file could add events to connected calendars until access is revoked. For a
  real deployment, encrypt them or keep them in a managed secret store.
