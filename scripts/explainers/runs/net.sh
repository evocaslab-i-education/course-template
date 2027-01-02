#!/usr/bin/env bash
# The commands behind the lines of net.out that name-to-page.html shows. Network numbers differ from run to run.
dig example.com A +noall +answer
curl -v --http1.1 https://example.com/
curl -sS https://no-such-name.example/
curl -sS https://127.0.0.1:9/
# The self-signed case needs a local TLS server with a self-signed certificate on port 18443.
curl -sS https://localhost:18443/
