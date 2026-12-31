{
  description = "Moro download manager";
  inputs.nixpkgs.url = "https://channels.nixos.org/nixpkgs-unstable/nixexprs.tar.zst";
  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "aarch64-darwin"
        "x86_64-linux"
      ];
      each =
        f:
        nixpkgs.lib.genAttrs systems (
          system:
          let
            pkgs = import nixpkgs {
              inherit system;
              # 7-Zip's decoder for multipart RAR files has a separate licence.
              config.allowUnfreePredicate = pkg: nixpkgs.lib.getName pkg == "7zz";
            };
            blood = import ./nix/blood.nix { inherit pkgs; };
          in
          f pkgs blood
        );
    in
    {
      packages = each (
        pkgs: blood:
        {
          inherit blood;
        }
        // pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin {
          extractor = pkgs._7zz-rar;
        }
      );
      devShells = each (
        pkgs: blood: {
          default = pkgs.mkShellNoCC (
            {
              packages = [
                blood
                pkgs.just
                pkgs.python3
                pkgs.nixfmt
              ]
              ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [
                pkgs.gitMinimal
                pkgs.clang
                pkgs.lld
              ];
              BLOOD_CC = if pkgs.stdenv.hostPlatform.isDarwin then "/usr/bin/clang" else "clang";
              MORO_BLOOD_DIR = "${blood}/libexec/blood";
            }
            // pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isDarwin {
              MORO_7Z = "${pkgs._7zz-rar}/bin/7zz";
              MORO_7Z_DOC = "${pkgs._7zz-rar.doc}/share/doc/7zz";
              shellHook = "unset DEVELOPER_DIR SDKROOT";
            }
          );
        }
      );
    };
}
