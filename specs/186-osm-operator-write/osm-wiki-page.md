# Testo della pagina wiki «Automated edits/<account>»

Da pubblicare su https://wiki.openstreetmap.org/wiki/Automated_edits/<account> dal responsabile del progetto, in inglese. Sostituire `<account>` con il nome dell'account dedicato.

---

== Who ==
Account `<account>`, operated by the maintainer of dc-monitor (https://github.com/agent-engineering-studio/dc-monitor).

== What and why ==
dc-monitor maps data centres from OpenStreetMap and estimates their electricity emissions. Some data centres have no `operator` tag although a public page (of the operator, of a public body or of a newspaper) names it. The account adds that tag so the information is available to everyone.

== Algorithm ==
After each monthly scheduled calculation, which reads OpenStreetMap:
# Take data centre objects (`telecom`, `building` or `industrial` = `data_center`/`data_centre`) without `operator`.
# Keep only those for which the project holds exactly one operator, quoted verbatim from a public source whose link to the object is certain (file `data_reference/calibration_sites.csv`).
# Read the current object again. Skip it if it now has `operator` or `owner`, or is no longer a data centre.
# Add `operator=*`. No existing tag is changed. No object is created, moved or deleted. No geometry is touched.
An object is written only once: if someone removes the tag, it is not added again. At most 50 objects per run. One changeset per source page, with `bot=yes`, `source` and the link to the discussion.

== Scope today ==
Italy only. A handful of objects at the first run.

== Licence of sources ==
Only the name of the operator is taken, as a fact stated on the cited page. No database is copied. Feedback on this point is welcome.

== Opting out ==
Comment on the changeset or on this page; the object is removed from the source file and the edit can be reverted.

== Consultation ==
Link to the community post: (to be added).
