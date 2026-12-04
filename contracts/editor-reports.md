# Archive reports and historical Editor reads

## Writing, review and publication

Main can dispatch each selected article to a drafting Executor while retrieval continues for other articles. Draft HTML stays in the task cache. Strict reports undergo Term and QnA review and resolve any required Pedia updates before the runtime releases the approved draft. Casual and Serious drafts proceed without automated review. Executor requests publication, and the Explorer confirms in the originating conversation. The Archive stores the immutable entry and HTML together. Interrupted writes are recovered before exposure. Reports use `r-` plus 32 lowercase hexadecimal digits. The entry records its title, summary, original SHA-256 and file location, and a nonempty ordered list of document IDs the report actually covers.

Import can preserve the identity, SHA-256 and correction provenance of a report whose HTML is unavailable. An available original must match its SHA-256. Imported coverage retains position and count. A missing document entry is represented by `d-unknown`. A known document whose file is offline retains its own ID. Neither later document registration nor credibility reassessment changes the immutable coverage list.

Credibility records carry the report ID, decision, reason and supporting evidence. The current decision is displayed separately from the immutable original. Changing report content requires a separate correction task and a new ID. Only confirmed publication of the replacement retires the old original and entry. The new record identifies its predecessor. A retired ID resolves to a deletion notice and is never redirected or reused.


## Historical Editor records

The desktop Library lists saved Editor report versions alongside archived reports. Each version opens its original claims and pinned writing preferences. The authenticated bridge reads citations with the owning task identity and version through `report_open` and `report_citation`. Zero-based citation indexes address pinned evidence. A character offset opens a bounded page of saved text. Abstract reads recheck the original task grant, and permanently removed evidence is surfaced.

Explorer ratings, rating-derived candidates and post-publication feedback handoffs are retired. Strict review receipts bind the approved draft digest to its sources.
