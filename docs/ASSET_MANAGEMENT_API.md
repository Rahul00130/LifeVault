# Asset API

All routes use /api/v1/assets and require a verified current user session. Mutations use CSRF and rate limits. Missing and foreign IDs share the same unavailable response.

- GET and POST /categories list system and custom choices and create an owner choice.
- GET and POST / list and register assets. Search, category, state, condition, brand, location, coverage, price, purchase date, favourite, sorting and offset are supported.
- GET and PUT /{asset_id} read detail and update with a revision. /lifecycle archives, restores and records lifecycle transitions. /viewed and /favourite update library preferences.
- /ocr-draft returns valid confirmed fields and eligible invoice rows. /duplicates checks matching owner identifiers and purchase data.
- /{asset_id}/documents links existing vault items. DELETE /{asset_id}/documents/{link_id} unlinks them.
- /{asset_id}/warranties creates warranties. PUT or DELETE on a warranty updates or retires it. /warranties/{warranty_id}/claims allows recorded claim creation and update.
- /{asset_id}/services allows creation, update and removal from active records. /maintenance and /maintenance/{identifier}/action schedule, complete, skip, reschedule or cancel maintenance.
- /reports/{kind} returns warranty, claim, service, maintenance or financial data. /{asset_id}/depreciation estimates value on request. /{asset_id}/reminder-candidates exposes validated Phase 09 labels and dates to authorized callers.

See Swagger for input schemas and paths. Empty search and dashboard responses contain real zero results.
