{ pkgs }:
let
  darwin = pkgs.stdenv.hostPlatform.isDarwin;
  target = if darwin then "macos-arm64" else "linux-x86_64";
in
pkgs.stdenvNoCC.mkDerivation rec {
  pname = "blood";
  version = "0.0.23";
  src = pkgs.fetchurl {
    url = "https://github.com/anomalyco/blood/releases/download/v${version}/blood-${version}-${target}.tar.gz";
    sha256 = if darwin then
      "f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355"
    else
      "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a";
  };
  sourceRoot = ".";
  dontConfigure = true;
  dontBuild = true;
  dontFixup = darwin;
  dontStrip = true;
  nativeBuildInputs = pkgs.lib.optionals (!darwin) [ pkgs.autoPatchelfHook ];
  buildInputs = pkgs.lib.optionals (!darwin) [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
  installPhase = ''
    mkdir -p $out/libexec/blood $out/bin
    cp -R blood blood-dev std-store share LICENSE *NOTICES* UNICODE-LICENSE* $out/libexec/blood/
    ln -s ../libexec/blood/blood $out/bin/blood
    ln -s ../libexec/blood/blood-dev $out/bin/blood-dev
  '';
}
