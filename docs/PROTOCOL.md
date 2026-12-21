# OMRON HEM-7156T — protocolo (RE de 21/12/2026)

Fontes: OMRON connect `com.omronhealthcare.omronconnect` 2026.11.26 (APKPure), decompilado com jadx/REA;
arquivos de definição oficiais baixados do bucket público da OMRON; omblepy (`deviceSpecific/hem-7156t.py`)
como conferência independente. Evidência REA (jadx headless, APK sha256 `bee04b74…aca53`):
`OHQWlCommand.k` = createSingleAccess, `ev_bfa13bbc…e322b1`. Legenda: ✅ visto no aparelho real · 📄 lido no app/definição · ❓ não confirmado.

## Aparelho

- ✅ Testado com um HEM-7156T-BR (`0000/065D`) num adaptador Bluetooth local do HA (BlueZ).
- ✅ Anúncio em modo "P": serviço 16-bit `0x1810` (Blood Pressure), fabricante `0x020E` = `01 08 00 00 00`.
- 📄 No app: grupo 1402 = `0000/057A` (HEM-7156T-AP). Variantes com o mesmo mapa: `047A` (-AAP), `057A` (-AP),
  `065D` (**-BR**), `067A` (-LA). O nome `BLEsmart_CCCCMMMM…` traz categoria e modelo.

## Anúncio (fabricante 0x020E, depois do company id) — `OHQBleManager.a()`

| byte | conteúdo |
|---|---|
| 0 | tipo (app decodifica 3/8/9/10; o -BR manda 1) |
| 1 | bits 0-1 usuários registrados · 0x04 relógio inválido · 0x08 **modo pareamento** · 0x10 streaming · 0x40 transferência forçada |

## Definições (memória EEPROM) — nuvem, sem login

`definitionfileslibrarykt/a.java`: duas chaves AES-CBC embutidas no app decifram
a base `https://storage.googleapis.com/ohq-device-config-files-prod/6db1d0bc-f742-4779-ad67-f13dbb77fb66/`.
Arquivos por modelo: `<categoria>/<modelo>/{DeviceConfig.sys, OtherInfo.json, SettingReadIndex.json,
SettingWriteIndex.json, VitalDataIndexes.json}` (1666 arquivos, 333 modelos; listagem `?prefix=` aberta).

HEM-7156T (`connect_type=WLS3.0`, 1 usuário, `byteOrder=1` = little endian, bits contados a partir do LSB):

- Configurações: leitura `0x10`, escrita `0x54` (0x44 bytes). Offsets dos JSON são relativos a `0x10`.
  ✅ Só se lê nos blocos do `DeviceConfig.sys`: `0x10`/16, `0x20`/14, `0x2E`/14, `0x3C`/16 (`0x4C..0x53` nunca).
  Pedido fora do bloco volta como quadro de 8 bytes sem dados com resultado `E3`.
  - `0x10+0`: ponteiro do último slot (0..59) · `+4`: não enviados (`0x8000` = zerado)
  - bloco 3 (`+0x2C`, 16 B): 14 dados + soma de 8 bits + `00`. Relógio (ID 1001/100E) em `+52..57`
    (ano−2000, mês, dia, hora, min, seg). Escrever em `0x54+0x2C`. 📄 checksum em `h0.s()` modo 0.
- Medições: 60 × 16 B a partir de `0x98`:

| bytes | campo (código OMRON) |
|---|---|
| 0 | sistólica − 25 (0001) |
| 1 | diastólica (0002) |
| 2 | pulso (0003) |
| 3 bits 0-5 | ano − 2000 |
| 4-5 (LE) | bits 0-4 hora · 5-9 dia · 10-13 mês · 14 batimento irregular (0006) · 15 movimento (0007 = só sem IHB) |
| 6-7 (LE) | bits 0-5 seg · 6-11 min · 12 CuffFlag (0008) · 14-15 código 000A ❓ |
| 9 | nibbles 000B / 000C ❓ (não mostrados pelo app) |
| 10-11 (LE) | número de sequência |

✅ Lidas uma a uma (`0x98 + 16·i`, 16 B), como o app. Slot ainda não usado responde resultado `E4` (sem dados);
os slots enchem a partir do 0, então o primeiro `E4` encerra a lista. Slot apagado = `FF`×16. Leituras sem relógio válido são guardadas (`getNoTimeData=1`).

## GATT (serviço `ecbe3980-c9a2-11e1-b1bd-0002a5d5c51b`) — `OHQBleWlpDevice`, `OHQWlCommand`

- TX (write): `db5b55e0…`, `e0b8a060…`, `0ae12b00…`, `10e1ba60…` — quadros quebrados em pedaços de 16 B.
- RX (notify): `49123040…`, `4d0bf320…`, `5128ce60…`, `560f1420…` — junta pelo byte 0 (tamanho); XOR do quadro = 0.
- Chave/desbloqueio `b305b680-aee7-11e1-a730-0002a5d5c51b` (notify + write):
  - `02` + 16×`00` → `82 00`: entra em programação de chave (só com "P" piscando)
  - `00` + chave(16) → `80 00`: registra a chave (o app usa uma por celular; o HA gera a dele)
  - `01` + chave(16) → `81 00`: autentica a sessão
- Quadros (BCC = XOR):
  - início `08 00 00 00 00 10 00 18` → `.. 80 00 ..`
  - leitura `08 01 00 AH AL N 00 BCC` → `len 81 00 AH AL N dados… 00 BCC`
  - escrita `len 01 C0 AH AL N dados… 00 BCC` → `.. 81 C0 ..`
  - fim `08 0F 00 00 00 00 00 07` → `.. 8F 00 .. status`
  - resultado no penúltimo byte (`data_response_result_byte_offset=-2`): `00` ok, `E3` bloco inválido, `E4` vazio.

### Validado ao vivo (✅)

- Gravar a chave exige o link **com bond BLE** (sem bond, `02` responde `82 08`). Funcionou com pareamento
  antes de conectar (`BleakClient(pair=True)`); `pair()` depois de conectar dava `AuthenticationFailed`.
- Depois do `80 00` é preciso uma sessão início/fim; sem ela a chave não fica gravada (o próximo `01` dá `81 04`).
- `81 04` também aparece se o link com bond ainda não cifrou: ligar notify do RX antes do `01` e repetir.
- O bond fica no BlueZ do adaptador local: **proxy ESPHome não serve** (`ESP_GATT_ERROR`). A integração
  conecta só por adaptador local, contornando o wrapper do HA que escolhe o caminho pelo RSSI.
- Depois da medição o medidor anuncia por poucos segundos e aceita conexão; a sincronização automática
  conecta ~5 s depois. Durante a medição ele anuncia mas não aceita conexão. Toque curto no botão Bluetooth
  também abre uma janela de transferência.
- Fabricante no anúncio fora do modo P: `01 00 NN 00 NN` (NN acompanha o número de medições guardadas).
- Relógio: escrita do bloco 3 em `0x80` aceita sem erro (o relógio já estava certo, então a mudança em si não foi observada).

Aparelhos mais novos usam a pilha OHQ com AES-CCM nativo (`libnativeOmsec.so`, serviço `0xFE4A`); o HEM-7156T não.

## Nuvem OMRON connect (mapeada, não usada pela integração)

Resumo: app "Voltron" → `https://vlt-mobile-api.prd.us.ohiomron.com/prd`,
`POST login {emailAddress,password,country,app:"OCM"}` → `accessToken` (header `Authorization` cru, sem Bearer;
POST com `Checksum: sha256(corpo)`), leituras em `GET sync/bp?nextpaginationKey&lastSyncedTime&phoneIdentifier`.
❓ O Brasil está `Enabled:false` nesse app (região NA); o app asiático (Kii) aceita BR, mas via RPCs não decodificadas.
A integração é 100% local: a nuvem só fornece o mapa de memória acima.
