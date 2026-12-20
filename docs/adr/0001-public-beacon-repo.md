# 0001 — A public repository for the beacon

**Status:** Accepted

Everything needed to decode a SOARR beacon lives in this public repository:
the specification, the protobuf schema, a reference decoder, test vectors and
the SatYAML file. Radio amateurs and SatNOGS need all of it, and the
repositories it came from are either private or about something else
(rejected: keeping the schema in the private flight-software repository and
publishing copies, which would drift apart).

- **The schema is owned here.** The flight software uses a tagged version of
  `beacon.proto`. Nothing flows the other way.
- **The schema is not frozen yet.** Releases are `0.x` and fields may change
  freely. Tagging `v1.0.0` freezes it: from then on CI rejects breaking
  changes, and field numbers are never reused.
- **Only the server can authenticate a beacon.** The MAC needs the secret key,
  so this repository contains no key except a public test key, and `verify`
  takes the key as a required argument.
- **The server and the web tool live elsewhere**, in
  `soarr-mcs-satnogs-wrapper`, and use this repository as a library.
- **Licences:** MIT for the code, CC-BY-4.0 for `spec/`.

**Consequence:** a beacon field changes here first, then in the flight
software. Until `v1.0.0`, a decoder only matches frames built from the same
version of the schema.
