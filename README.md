# makepad-relax-prebuilt

Prebuilt binaries of [Relax](https://github.com/makepad/relax), Makepad's live
compiler and JIT runtime for Rust, which runs a Cargo package straight from
source with no rustc, LLVM or linker in the loop. They are published as the
assets of a [GitHub
release](https://github.com/KSXGitHub/makepad-relax-prebuilt/releases).

Relax publishes no binaries and no versions of its own: upstream has no tags,
and its README has you build `relax` from a clone and keep the clone where it
is, because the binary reads its `std` sources from the checkout it was built
in. That takes a Rust toolchain and a few minutes of compiling, which a
continuous-integration job or a fresh development container pays on every run.
This repository pays it once per release, and lays the archive out so that the
`relax` inside it finds the `std` shipped beside it wherever it is unpacked.

Relax describes itself as experimental: an AI-generated reimplementation of
Rust, not affiliated with the Rust project, for the edit-run loop rather than
for building what you ship. Read [its
README](https://github.com/makepad/relax#readme) before relying on it.

## How a release is named

A release is named `<date>.<commit>-<build revision>`, such as
`20261202.dec2c5b-0`. The first part names the upstream commit the binary was
built from: the date it was committed in UTC, then the first seven hex digits
of its id. The release notes and `release.json` carry the full id. The second
part counts the builds of that same commit, and goes up when the packaging
changes while the upstream commit does not.

## What a release holds

An archive per target, holding the `relax` executable, the `std` sources it
compiles every program against, and the licence and notice of Relax. The release
notes list every asset with its size, and state the glibc version and the shared
libraries the binary needs, as read off the binary itself.

The archive unpacks into one directory and needs no further moving. Inside it,
`relax` sits at `target/release/relax` and `std` at `libs/relax/compiler/std`,
which is where the two are in an upstream checkout after
`cargo build --release`. Relax looks for `std` three directories above its own
executable, after following symbolic links, so the two have to stay in that
arrangement. `bin/relax` is a relative link to the executable, and so is
anything else that points at it.

## Installing

`install.py` reads the release's own description of itself, so it needs no
argument, and nothing but a Python 3 standard library.

```bash
curl -fsSLO https://github.com/KSXGitHub/makepad-relax-prebuilt/releases/latest/download/install.py
```

```bash
python3 install.py
```

```bash
export PATH="$HOME/.local/share/makepad-relax/bin:$PATH"
```

Each release goes into a directory of its own, named after its tag, inside
`$XDG_DATA_HOME/makepad-relax`, or `~/.local/share/makepad-relax` when
`XDG_DATA_HOME` is unset. The installer then points `bin/relax` there at the
release it installed. Installing a newer release therefore leaves the files of
the older one alone, so a `relax` that is still running keeps reading the `std`
it started with. `--list` shows what the release holds, `--release <tag>` pins
a release other than the latest, and `--home <dir>` installs somewhere of your
choosing.

To install by hand instead, unpack the archive into any directory and run the
`bin/relax` inside it, or link to it from a directory on `PATH`:

```bash
mkdir -p ~/relax
tar -xzf relax-<tag>-x86_64-unknown-linux-gnu.tar.gz -C ~/relax
~/relax/bin/relax --version
```

Then run a package from its own directory, naming the package rather than a
path, as upstream describes:

```bash
relax run --quiet hello
relax test hello
relax check hello
```

### What you need

| prerequisite                       | why                                                            |
| ---------------------------------- | -------------------------------------------------------------- |
| x86_64 Linux with glibc            | the only target built so far                                   |
| OpenSSL 3                          | the binary links `libssl.so.3` and `libcrypto.so.3`            |
| network access to crates.io        | Relax fetches a package's crates.io dependencies itself        |
| the release's `bin` on `PATH`      | an installer cannot edit your `PATH`                           |

No Rust toolchain is needed to run, test or check a package. A dependency that
compiles C is the exception: `relax --allow-c` builds it with cargo and the
system C compiler.

### Other platforms

Only x86_64 Linux with glibc is built here. Upstream says Relax generates code
for x86-64 and AArch64, and that its tests pass on Linux x86-64 and macOS arm64
and Windows is untested.

## Verifying what you downloaded

Every release carries `SHA256SUMS` over all of its assets:

```bash
sha256sum --check --ignore-missing SHA256SUMS
```

Every asset also carries a GitHub build attestation, which ties it to the
workflow run and the commit that produced it:

```bash
gh attestation verify <asset> --repo KSXGitHub/makepad-relax-prebuilt
```

## Reproducing a release

This section is for somebody who wants to rebuild a release rather than download
it, and assumes a clone of this repository at the release's tag.

Everything the build consumes is pinned. The Relax source is the commit
`upstream-commit` names, and the Rust toolchain is the release
`rust-toolchain.toml` names. Upstream commits no `Cargo.lock`, so the build
generates one offline and stops if any package in it comes from a registry or a
git repository rather than from the source tree, because such a package would be
resolved against whatever the registry held on the day. rustc gets no flags
beyond what cargo's release profile gives it, whatever `RUSTFLAGS` or a cargo
configuration file in your home directory says, because Relax hashes the flags
it was compiled with into the binary. Every timestamp in the archive is the
upstream commit date rather than the time of the build, and the archive is
written with its entries sorted and its ownership dropped.

The build directory is part of the build rather than a matter of taste, because
`relax` compiles in the path of the checkout it was built from as the last
place it looks for `std`. Building elsewhere produces different checksums.
`tools/lib/layout.py` holds the default.

```bash
just build
```

Then compare what came out against the checksums the release carries, which
needs the GitHub CLI:

```bash
just compare-release 20261202.dec2c5b-0
```

It gives a verdict per asset: matching, differing, missing from the rebuild, or
produced by the rebuild and absent from the release. The
[reproducibility workflow](.github/workflows/reproducibility.yaml) runs the
same build and the same comparison with the cache switched off, and is started
by hand rather than on a schedule.

Before `20261202.dec2c5b-0` was tagged, its archive was built on a GitHub
runner and on another Ubuntu 24.04 machine with a different home directory, and
the two archives were byte for byte the same.

## Building it yourself

This section is for somebody working on this repository.

`just --list` names every task. `just check` runs the checks that need no build.
`just build` fetches the source, builds `relax` and writes the archive, and
needs `rustup` and a C toolchain to link with. `just smoke-test` then installs
the archive into a scratch directory and runs packages through it with the
build tree moved aside and no Rust toolchain on `PATH`. `just bump` pins the tip
of upstream's `main`, or `just bump <commit>` a commit of your choosing.

[CLAUDE.md](CLAUDE.md) holds the conventions this repository is written to. It
is addressed to the AI agents that work on it rather than to you, but it is the
place those conventions are recorded.

## Licences

The build scripts and everything else original to this repository are under the
[MIT licence](LICENSE.md). The binary and the `std` sources are not: Relax is
distributed under its own terms, and its `NOTICE` names the code it ports from
the Rust project and elsewhere. The archive carries both under
`share/licenses/relax/`.
