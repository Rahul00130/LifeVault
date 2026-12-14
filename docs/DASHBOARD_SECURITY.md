# Dashboard security

Authenticated requests scope aggregation to the session owner. Private responses use no-store headers. Widget settings use a dedicated encrypted preference under the existing owner key. CSRF and rate limits protect writes. The activity timeline shows selected machine event names, source labels and dates. It omits raw audit payloads. The palette indexes application routes. Visual privacy removes detailed widget content and hides the account name and notification bell while the mode is on. It does not extend encryption or access control. Sensitive query data stays in memory.

Insight preference writes follow the same security boundary as layout writes, with a distinct namespace. The chart subtree is unmounted in visual privacy mode, including tooltips and text equivalents. Normal uploads, live OCR and SMTP still use their independent activation controls.
