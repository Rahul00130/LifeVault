# Document versions

```mermaid
flowchart LR
  Old[Existing version] --> Restore[Authorize and decrypt historical version]
  Upload[New upload] --> Check[Validate and scan]
  Restore --> New[Build a new version under owner quota]
  Check --> New
  New --> Envelope[Fresh document DEK]
  Envelope --> Current[Latest available version]
```

The server retains historical versions and displays the latest available version. Restoration creates a new version with a new DEK. Original versions and their wrapped keys remain available until the document is permanently deleted. Version uploads use the existing document's metadata and can store an encrypted version note. The file name remains encrypted in version metadata.
