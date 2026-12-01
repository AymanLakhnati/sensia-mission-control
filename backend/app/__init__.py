"""Sensia Mission Control backend."""

import truststore

# Verify TLS against the operating system's certificate store. Needed where antivirus
# or a corporate proxy inspects HTTPS. Certificate verification stays on.
truststore.inject_into_ssl()
