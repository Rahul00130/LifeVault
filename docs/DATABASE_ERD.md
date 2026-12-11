# LifeVault database ER diagram

This diagram covers all model tables. The FK tuple beside each edge identifies the child columns. Crow's feet represent permitted multiplicity, rather than application authorization.
Alembic's independent revision-tracking table is excluded from the feature graph.

```mermaid
erDiagram
    users {
        uuid id PK
    }
    user_profiles {
        uuid id PK
        uuid profile_image_version_id FK
        uuid owner_id FK
    }
    user_sessions {
        uuid id PK
        uuid user_id FK
    }
    email_verification_tokens {
        uuid id PK
        uuid user_id FK
    }
    password_reset_tokens {
        uuid id PK
        uuid user_id FK
    }
    user_security_settings {
        uuid id PK
        uuid user_id FK
    }
    recovery_codes {
        uuid id PK
        uuid user_id FK
    }
    roles {
        uuid id PK
    }
    user_roles {
        uuid id PK
        uuid user_id FK
        uuid role_id FK
        uuid granted_by_id FK
    }
    family_groups {
        uuid id PK
        uuid owner_id FK
    }
    family_members {
        uuid id PK
        uuid family_group_id FK
        uuid user_id FK
    }
    family_invitations {
        uuid id PK
        uuid family_group_id FK
        uuid owner_id FK
    }
    family_profiles {
        uuid id PK
        uuid family_group_id FK
        uuid linked_user_id FK
        uuid owner_id FK
    }
    family_permissions {
        uuid id PK
        uuid family_group_id FK
        uuid profile_id FK
        uuid grantee_user_id FK
        uuid owner_id FK
    }
    categories {
        uuid id PK
    }
    folders {
        uuid id PK
        uuid parent_id FK
        uuid owner_id FK
    }
    documents {
        uuid id PK
        uuid folder_id FK
        uuid category_id FK
        uuid family_profile_id FK
        uuid owner_id FK
    }
    document_versions {
        uuid id PK
        uuid document_id FK
        uuid derivative_of_id FK
        uuid owner_id FK
    }
    document_version_keys {
        uuid id PK
        uuid version_id FK
        uuid owner_id FK
    }
    tags {
        uuid id PK
        uuid owner_id FK
    }
    document_tags {
        uuid id PK
        uuid document_id FK
        uuid tag_id FK
        uuid owner_id FK
    }
    document_favorites {
        uuid id PK
        uuid document_id FK
        uuid owner_id FK
    }
    ocr_jobs {
        uuid id PK
        uuid version_id FK
        uuid owner_id FK
    }
    ocr_results {
        uuid id PK
        uuid job_id FK
        uuid owner_id FK
    }
    ocr_corrections {
        uuid id PK
        uuid result_id FK
        uuid editor_id FK
        uuid owner_id FK
    }
    asset_categories {
        uuid id PK
    }
    assets {
        uuid id PK
        uuid category_id FK
        uuid replacement_asset_id FK
        uuid owner_id FK
    }
    asset_documents {
        uuid id PK
        uuid asset_id FK
        uuid document_id FK
        uuid owner_id FK
    }
    warranties {
        uuid id PK
        uuid asset_id FK
        uuid warranty_document_id FK
        uuid owner_id FK
    }
    warranty_claims {
        uuid id PK
        uuid warranty_id FK
        uuid owner_id FK
    }
    service_records {
        uuid id PK
        uuid asset_id FK
        uuid document_id FK
        uuid owner_id FK
    }
    maintenance_schedules {
        uuid id PK
        uuid asset_id FK
        uuid owner_id FK
    }
    insurance_types {
        uuid id PK
    }
    insurance_policies {
        uuid id PK
        uuid type_id FK
        uuid owner_id FK
    }
    insurance_documents {
        uuid id PK
        uuid policy_id FK
        uuid document_id FK
        uuid owner_id FK
    }
    insurance_renewals {
        uuid id PK
        uuid policy_id FK
        uuid owner_id FK
    }
    bill_categories {
        uuid id PK
    }
    bills {
        uuid id PK
        uuid category_id FK
        uuid invoice_document_id FK
        uuid owner_id FK
    }
    bill_payments {
        uuid id PK
        uuid bill_id FK
        uuid receipt_document_id FK
        uuid currency FK
        uuid owner_id FK
    }
    subscriptions {
        uuid id PK
        uuid owner_id FK
    }
    subscription_payments {
        uuid id PK
        uuid subscription_id FK
        uuid invoice_document_id FK
        uuid currency FK
        uuid owner_id FK
    }
    expense_categories {
        uuid id PK
    }
    expenses {
        uuid id PK
        uuid category_id FK
        uuid invoice_document_id FK
        uuid bill_payment_id FK
        uuid subscription_payment_id FK
        uuid currency FK
        uuid owner_id FK
    }
    reminders {
        uuid id PK
        uuid document_id FK
        uuid warranty_id FK
        uuid policy_id FK
        uuid bill_id FK
        uuid subscription_id FK
        uuid maintenance_id FK
        uuid owner_id FK
    }
    reminder_rules {
        uuid id PK
        uuid reminder_id FK
        uuid owner_id FK
    }
    reminder_occurrences {
        uuid id PK
        uuid rule_id FK
        uuid owner_id FK
    }
    notification_channels {
        uuid id PK
    }
    notifications {
        uuid id PK
        uuid occurrence_id FK
        uuid channel_id FK
        uuid owner_id FK
    }
    notification_preferences {
        uuid id PK
        uuid channel_id FK
        uuid owner_id FK
    }
    notification_delivery_attempts {
        uuid id PK
        uuid notification_id FK
        uuid owner_id FK
    }
    background_jobs {
        uuid id PK
        uuid occurrence_id FK
        uuid ocr_job_id FK
        uuid owner_id FK
    }
    job_execution_ledger {
        uuid id PK
        uuid job_id FK
        uuid owner_id FK
    }
    scheduler_jobs {
        string id PK
    }
    shared_links {
        uuid id PK
        uuid document_id FK
        uuid owner_id FK
    }
    document_access_grants {
        uuid id PK
        uuid document_id FK
        uuid recipient_id FK
        uuid owner_id FK
    }
    share_access_events {
        uuid id PK
        uuid shared_link_id FK
        uuid grant_id FK
        uuid actor_id FK
        uuid owner_id FK
    }
    document_health_checks {
        uuid id PK
        uuid version_id FK
        uuid owner_id FK
    }
    sensitive_information_detections {
        uuid id PK
        uuid version_id FK
        uuid owner_id FK
    }
    document_redaction_jobs {
        uuid id PK
        uuid source_version_id FK
        uuid result_version_id FK
        uuid owner_id FK
    }
    emergency_access_grants {
        uuid id PK
        uuid grantee_id FK
        uuid document_id FK
        uuid owner_id FK
    }
    emergency_access_requests {
        uuid id PK
        uuid grant_id FK
        uuid requester_id FK
        uuid reviewed_by_id FK
        uuid owner_id FK
    }
    backup_metadata {
        uuid id PK
        uuid owner_id FK
    }
    security_events {
        uuid id PK
        uuid subject_id FK
    }
    audit_logs {
        uuid id PK
        uuid actor_id FK
        uuid subject_id FK
    }
    assets ||--o{ asset_documents : "owner_id, asset_id"
    documents ||--o{ asset_documents : "owner_id, document_id"
    users ||--o{ asset_documents : "owner_id"
    asset_categories o|--o{ assets : "category_id"
    assets o|--o{ assets : "owner_id, replacement_asset_id"
    users ||--o{ assets : "owner_id"
    users o|--o{ audit_logs : "actor_id"
    users o|--o{ audit_logs : "subject_id"
    reminder_occurrences o|--o{ background_jobs : "owner_id, occurrence_id"
    ocr_jobs o|--o{ background_jobs : "owner_id, ocr_job_id"
    users ||--o{ background_jobs : "owner_id"
    users ||--o{ backup_metadata : "owner_id"
    bills ||--o{ bill_payments : "owner_id, bill_id, currency"
    documents o|--o{ bill_payments : "owner_id, receipt_document_id"
    users ||--o{ bill_payments : "owner_id"
    bill_categories ||--o{ bills : "category_id"
    documents o|--o{ bills : "owner_id, invoice_document_id"
    users ||--o{ bills : "owner_id"
    documents ||--o{ document_access_grants : "owner_id, document_id"
    users ||--o{ document_access_grants : "owner_id"
    users ||--o{ document_access_grants : "recipient_id"
    documents ||--o| document_favorites : "owner_id, document_id"
    users ||--o{ document_favorites : "owner_id"
    users ||--o{ document_health_checks : "owner_id"
    document_versions ||--o{ document_health_checks : "owner_id, version_id"
    document_versions o|--o| document_redaction_jobs : "owner_id, result_version_id"
    document_versions ||--o{ document_redaction_jobs : "owner_id, source_version_id"
    users ||--o{ document_redaction_jobs : "owner_id"
    documents ||--o{ document_tags : "owner_id, document_id"
    tags ||--o{ document_tags : "owner_id, tag_id"
    users ||--o{ document_tags : "owner_id"
    users ||--o{ document_version_keys : "owner_id"
    document_versions ||--o{ document_version_keys : "owner_id, version_id"
    document_versions o|--o{ document_versions : "owner_id, derivative_of_id"
    documents ||--o{ document_versions : "owner_id, document_id"
    users ||--o{ document_versions : "owner_id"
    categories o|--o{ documents : "category_id"
    family_profiles o|--o{ documents : "owner_id, family_profile_id"
    folders o|--o{ documents : "owner_id, folder_id"
    users ||--o{ documents : "owner_id"
    users ||--o{ email_verification_tokens : "user_id"
    users ||--o{ emergency_access_grants : "grantee_id"
    documents ||--o{ emergency_access_grants : "owner_id, document_id"
    users ||--o{ emergency_access_grants : "owner_id"
    emergency_access_grants ||--o{ emergency_access_requests : "owner_id, grant_id, requester_id"
    users ||--o{ emergency_access_requests : "owner_id"
    users o|--o{ emergency_access_requests : "reviewed_by_id"
    expense_categories ||--o{ expenses : "category_id"
    bill_payments o|--o{ expenses : "owner_id, bill_payment_id, currency"
    documents o|--o{ expenses : "owner_id, invoice_document_id"
    subscription_payments o|--o{ expenses : "owner_id, subscription_payment_id, currency"
    users ||--o{ expenses : "owner_id"
    users ||--o{ family_groups : "owner_id"
    family_groups ||--o{ family_invitations : "owner_id, family_group_id"
    users ||--o{ family_invitations : "owner_id"
    family_groups ||--o{ family_members : "family_group_id"
    users ||--o{ family_members : "user_id"
    family_members ||--o{ family_permissions : "family_group_id, grantee_user_id"
    family_profiles ||--o{ family_permissions : "family_group_id, profile_id"
    family_groups ||--o{ family_permissions : "owner_id, family_group_id"
    users ||--o{ family_permissions : "owner_id"
    family_members o|--o{ family_profiles : "family_group_id, linked_user_id"
    family_groups ||--o{ family_profiles : "owner_id, family_group_id"
    users ||--o{ family_profiles : "owner_id"
    folders o|--o{ folders : "owner_id, parent_id"
    users ||--o{ folders : "owner_id"
    documents ||--o{ insurance_documents : "owner_id, document_id"
    insurance_policies ||--o{ insurance_documents : "owner_id, policy_id"
    users ||--o{ insurance_documents : "owner_id"
    users ||--o{ insurance_policies : "owner_id"
    insurance_types ||--o{ insurance_policies : "type_id"
    insurance_policies ||--o{ insurance_renewals : "owner_id, policy_id"
    users ||--o{ insurance_renewals : "owner_id"
    background_jobs ||--o{ job_execution_ledger : "owner_id, job_id"
    users ||--o{ job_execution_ledger : "owner_id"
    assets ||--o{ maintenance_schedules : "owner_id, asset_id"
    users ||--o{ maintenance_schedules : "owner_id"
    notifications ||--o{ notification_delivery_attempts : "owner_id, notification_id"
    users ||--o{ notification_delivery_attempts : "owner_id"
    notification_channels ||--o{ notification_preferences : "channel_id"
    users ||--o{ notification_preferences : "owner_id"
    notification_channels ||--o{ notifications : "channel_id"
    reminder_occurrences o|--o{ notifications : "owner_id, occurrence_id"
    users ||--o{ notifications : "owner_id"
    users ||--o{ ocr_corrections : "editor_id"
    ocr_results ||--o{ ocr_corrections : "owner_id, result_id"
    users ||--o{ ocr_corrections : "owner_id"
    users ||--o{ ocr_jobs : "owner_id"
    document_versions ||--o{ ocr_jobs : "owner_id, version_id"
    ocr_jobs ||--o| ocr_results : "owner_id, job_id"
    users ||--o{ ocr_results : "owner_id"
    users ||--o{ password_reset_tokens : "user_id"
    users ||--o{ recovery_codes : "user_id"
    reminder_rules ||--o{ reminder_occurrences : "owner_id, rule_id"
    users ||--o{ reminder_occurrences : "owner_id"
    reminders ||--o{ reminder_rules : "owner_id, reminder_id"
    users ||--o{ reminder_rules : "owner_id"
    bills o|--o{ reminders : "owner_id, bill_id"
    documents o|--o{ reminders : "owner_id, document_id"
    maintenance_schedules o|--o{ reminders : "owner_id, maintenance_id"
    insurance_policies o|--o{ reminders : "owner_id, policy_id"
    subscriptions o|--o{ reminders : "owner_id, subscription_id"
    users ||--o{ reminders : "owner_id"
    warranties o|--o{ reminders : "owner_id, warranty_id"
    users o|--o{ security_events : "subject_id"
    users ||--o{ sensitive_information_detections : "owner_id"
    document_versions ||--o{ sensitive_information_detections : "owner_id, version_id"
    assets ||--o{ service_records : "owner_id, asset_id"
    documents o|--o{ service_records : "owner_id, document_id"
    users ||--o{ service_records : "owner_id"
    users o|--o{ share_access_events : "actor_id"
    document_access_grants o|--o{ share_access_events : "owner_id, grant_id"
    shared_links o|--o{ share_access_events : "owner_id, shared_link_id"
    users ||--o{ share_access_events : "owner_id"
    documents ||--o{ shared_links : "owner_id, document_id"
    users ||--o{ shared_links : "owner_id"
    documents o|--o{ subscription_payments : "owner_id, invoice_document_id"
    subscriptions ||--o{ subscription_payments : "owner_id, subscription_id, currency"
    users ||--o{ subscription_payments : "owner_id"
    users ||--o{ subscriptions : "owner_id"
    users ||--o{ tags : "owner_id"
    document_versions o|--o| user_profiles : "owner_id, profile_image_version_id"
    users ||--o| user_profiles : "owner_id"
    users o|--o{ user_roles : "granted_by_id"
    roles ||--o{ user_roles : "role_id"
    users ||--o{ user_roles : "user_id"
    users ||--o| user_security_settings : "user_id"
    users ||--o{ user_sessions : "user_id"
    assets ||--o{ warranties : "owner_id, asset_id"
    users ||--o{ warranties : "owner_id"
    documents o|--o{ warranties : "owner_id, warranty_document_id"
    users ||--o{ warranty_claims : "owner_id"
    warranties ||--o{ warranty_claims : "owner_id, warranty_id"
```
