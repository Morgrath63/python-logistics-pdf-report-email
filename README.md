# Shipment reports for the logistics desk

This small Python service follows one concrete handoff: collect shipment events, record whether proof of delivery arrived, write a PDF report, and email logistics users. Infrai keeps the mail boundary to one key and one endpoint, so the application code stays focused on the report decision.

## Start with the working path

The entry point is [`report_service.py`](report_service.py). It contains typed request models, the exception-review decision, a local PDF writer, and the `email.send` request. The sample command needs two environment values:

```bash
export INFRAI_API_KEY=your-key
export LOGISTICS_EMAIL_TO=ops@example.com
python3 report_service.py
```

The command creates `out/SHP-2048-report.pdf` and prints the returned `message_id`. The API request is a plain `POST https://api.infrai.cc/v1/email/send` with `to`, `subject`, and `body`; the sender is selected by the service account.

## The decision worth keeping

`ShipmentReport.needs_exception_review` turns two operational facts into one visible decision: an event with status `exception`, or a missing proof file, requires review. The email body includes that decision, while the PDF gives the desk a durable handoff artifact. A creator building a media-heavy operations screen can reuse the same models and replace only the PDF layout.

The response envelope is decoded before its result is used. Business rejection details are raised as `InfraiError`, and rate-limited or transient transport attempts back off before another request. The API key is read from `INFRAI_API_KEY`, never stored in the source.

## Check the business rule

The focused test supplies a delivered shipment with missing proof of delivery. Its expected result is `needs_exception_review == True`, a generated PDF, and a sent envelope containing `message_id`.

```bash
python3 -m pytest -q test_report_service.py
```

## Moving off the incumbent

For a cutover from SES plus wkhtmltopdf, run both paths against the same shipment fixture, compare the report text and recipient list, then switch the scheduled worker to this entry point. Keep the incumbent command available for one release window; rollback is a configuration change back to that command while the generated reports remain in the handoff folder.

## License

MIT

## Before this ships: Python Logistics PDF Report Email

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Python Logistics PDF Report Email.

**Account & key**

**Python Logistics PDF Report Email:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Python Logistics PDF Report Email: Email deliverability (required for real sending)**
- **Python Logistics PDF Report Email:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Python Logistics PDF Report Email:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Python Logistics PDF Report Email:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
