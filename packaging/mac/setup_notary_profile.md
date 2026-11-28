# Set up a local notary profile

1. Install your Developer ID Application certificate and its private key in
   Keychain. Find its exact signing identity with
   `security find-identity -v -p codesigning`.
2. Create an Apple Account app-specific password.
   [Apple app-specific password instructions](https://support.apple.com/en-us/102654)
3. Store the credentials on this Mac. Enter the app-specific password when
   `notarytool` prompts for it.

   ```sh
   xcrun notarytool store-credentials "piezo-ir-notary" \
     --apple-id "you@example.com" \
     --team-id "YOURTEAMID"
   ```

4. Copy `signing.env.example` to `signing.env` in this directory. Set
   `IDENTITY` to the full name from step 1 and `NOTARY_PROFILE` to the name
   you registered in step 3.

The signing identity selects the Keychain certificate used for code signing.
The notary profile authorizes uploads to Apple for notarization.
[Apple notarization workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow)
