// Generated from Browser\* (excluding release.txt) by build.ps1. Do not hand-edit.
function ExpectedBrowserFileCount(): Integer;
begin
  Result := 15;
end;
function ExpectedBrowserName(I: Integer): String;
begin
  case I of
    0: Result := 'click.js';
    1: Result := 'domains.js';
    2: Result := 'fonts/BarlowSemiCondensed-OFL.txt';
    3: Result := 'fonts/BarlowSemiCondensed-Regular.ttf';
    4: Result := 'fonts/BarlowSemiCondensed-SemiBold.ttf';
    5: Result := 'icon128.png';
    6: Result := 'icon16.png';
    7: Result := 'icon32.png';
    8: Result := 'icon48.png';
    9: Result := 'manifest.json';
    10: Result := 'mark.png';
    11: Result := 'popup.html';
    12: Result := 'popup.js';
    13: Result := 'send.js';
    14: Result := 'wordmark.svg';
  end;
  Result := '';
end;

function ExpectedBrowserHash(I: Integer): String;
begin
  case I of
    0: Result := 'b5353b16336658ccb8d63f8486c6497af0a4e1cf7f873b7693f1052c34c4a873';
    1: Result := 'dbf3e22006511b6a62deb7b640c980b1c7f5d301dbd811426224851fc586b0e4';
    2: Result := '186d750eb496a4c17a76385f82be6aea2ac1cf2de074a811d63786cf374ea73f';
    3: Result := 'e8c7242f612b13d026e18a94b63b0fd079e91a3faf009d1b6981dbb5f16d1153';
    4: Result := 'bd299f4bc5b44d30be8d42e9bad3a5df7d66af1cd55d0ed72a8b8916360a1424';
    5: Result := '51ed02f7f2a23de9123c356ab05dc1e37a66e298ff698f575f12a784fcb2e5e3';
    6: Result := '5b50aefeed931c65bf08e994bb6f6a3c1087b9cf512c42f49fdeef2e8994ca24';
    7: Result := '12ba0bed55faa29fb006f8fb234c3e86d3571ecbb0ed4c8043a893e6c741207b';
    8: Result := '88e100d97644ddfff7221ec2caafe8f25a59faa01dba680a393b431956fb61a8';
    9: Result := 'd618e070f9e261fcc5a9fc2b337168defbb512bd6299a12eee6853796ccae075';
    10: Result := '51ed02f7f2a23de9123c356ab05dc1e37a66e298ff698f575f12a784fcb2e5e3';
    11: Result := '9bac8b1195fe336ff7612be040a4bcd1a6eeee05181dd9beb13fbd53231e0d4b';
    12: Result := '95070040d7174fa55266abe6c70276b62b2301a70dccc33ebc7358494c13ecce';
    13: Result := '55412ac18b4914c4b21390b38fc977858ba8bf8acd37688d8f2b35ad5d53b7d0';
    14: Result := '0e31a7b00bf52e8b92eaa8e82fcc89d121132a796c1f76fd78b04b812a24ba63';
  end;
  Result := '';
end;