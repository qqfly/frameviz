# Maintainer decisions

[Ubuntu ARM64 build and acceptance](UBUNTU_ARM64.md) is a separate, mandatory Linux release lane for 0.7.1. Build once on Jammy, consume the same SDK and wheel on Jammy and Noble. Desktop/AppDir instructions apply only to existing desktop targets. Include the ARM64 wheel, SDK and standalone archive in the final inventory, and keep one shared examples ZIP.

The first-party copyright holder is qqfly and the project license is MIT. Preserve the license and copyright statement in redistributed substantial copies, and preserve each third-party component's own notices. Synthetic datasets are generated under the same first-party license and do not include earlier model/point-cloud assets. The original project icon is restored at the maintainer's explicit request; its provenance, declared rights and hashes are recorded in artwork/icon-source.json.

Use `version.json` for release and protocol versions. See [the release checklist](RELEASING.md) for evidence requirements. Updating a version does not upload or publish an artifact. Check the Git author identity, the exact contents of source and binary archives and the public release notes before publication.

The repository is https://github.com/qqfly/frameviz. Python packages use the [FrameViz PyPI project](https://pypi.org/project/frameviz/). JavaScript SDK packages remain private. Use locally packaged tarballs for the devkit. Keep credentials and signing profiles out of the repository.

The source dependency inventory includes development and optional native dependencies. Some third-party components have MPL or alternative license declarations; this project's MIT license does not replace those terms. A public binary needs an inventory/notices set for its actual contents and linkage, not merely the source lockfile SBOM. The source archive contains only manifest-listed first-party source, the two declared vendored headers, their notices, and generated fixtures and the explicitly restored project icon.

Maintenance helpers (`pnpm clean` and `clean:*`) are inspection-only: they list known paths inside this source tree and never remove shared package stores, user WebKit caches, runtime data, environments, or evidence. Review contents and process use before manually removing regenerated build outputs. This replaces the earlier global cache cleanup behavior.
