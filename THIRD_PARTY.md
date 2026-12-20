# Third-party components

The project license covers original Kestrel work. Dependencies retain their own licenses.

- The two bundled files [7z.exe and 7z.dll](versions/v4.0.17/Core/) are unmodified 7-Zip 26.06 components by Igor Pavlov. The worker embeds them during compilation. See the [full notice](versions/v4.0.17/Core/License.txt) and [upstream source and release](https://github.com/ip7z/7zip/releases/tag/26.06). The notice describes the LGPL, BSD terms and the unRAR restriction on parts of the DLL. To use a rebuilt version, replace both files with compatible x64 builds and recompile the worker before packaging.
- The [native package list](versions/v4.0.17/requirements-native.txt) includes libtorrent, curl_cffi and certifi. See the [libtorrent notice](versions/v4.0.17/libtorrent-LICENSE.txt).
- The [Python package list](versions/v4.0.17/requirements-build.txt) includes the desktop and packaging dependencies. Preserve their notices and those of bundled libraries, including Zstandard, when redistributing builds.
- The original Windows release includes a [dependency notice archive](https://github.com/shree23kadam/Kestrel/releases/download/v4.0.17/Kestrel-4.0.17-licenses.zip). Check the notices from the exact packages you distribute if you change dependencies.
- The Kestrel wordmark is a static rendering of Pricedown by Typodermic Fonts. The font software is not distributed or licensed under the project MIT license.
