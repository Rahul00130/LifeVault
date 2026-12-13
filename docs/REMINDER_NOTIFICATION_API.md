# Reminder and notification API

`GET /api/v1/notifications/operations` returns schema availability, scheduler and delivery coordination-lock presence, and pending and failed delivery counts for the authenticated owner. Lock presence does not measure last successful work.

Reminder routes are under `/api/v1/reminders`, occurrence actions under `/api/v1/reminder-occurrences`, and inbox, preferences, delivery and browser routes under `/api/v1/notifications`. Swagger describes inputs. Reads are owner-scoped and authenticated. Writes require CSRF and existing action-specific rate limiting. The browser claim returns only an opaque attempt ID. Delivery history returns redacted machine outcomes.
