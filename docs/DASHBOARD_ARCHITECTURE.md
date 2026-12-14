# Dashboard architecture

The authenticated overview composes independent widget queries. Dashboard endpoints reuse vault statistics, asset and warranty views, canonical finance reports, and reminder calendars. Widget failure stays local to the widget. The account navigation and source pages keep their existing routes. The reminder header and overview reuse the inbox query.

Asset purchase totals and category counts are grouped in SQL. Dashboard subscription summaries omit private lists and price history from the payload. Chart rendering sits behind its own lazy import and text metrics render independently. Upcoming responsibilities load when expanded and keep source deadlines separate from reminder occurrences.
