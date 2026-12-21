<p align="center">
  <img src="custom_components/omron/brand/logo@2x.png" alt="OMRON" height="128">
</p>

# OMRON

[![Tests](https://github.com/hudsonbrendon/ha-omron/actions/workflows/tests.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/tests.yml)
[![Hassfest](https://github.com/hudsonbrendon/ha-omron/actions/workflows/hassfest.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/hassfest.yml)
[![HACS](https://github.com/hudsonbrendon/ha-omron/actions/workflows/validate.yml/badge.svg)](https://github.com/hudsonbrendon/ha-omron/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/hudsonbrendon/ha-omron?sort=semver)](https://github.com/hudsonbrendon/ha-omron/releases)
[![Downloads](https://img.shields.io/github/downloads/hudsonbrendon/ha-omron/total)](https://github.com/hudsonbrendon/ha-omron/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12.0%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![License](https://img.shields.io/github/license/hudsonbrendon/ha-omron)](LICENSE)

Integração 100% local (Bluetooth) para medidores de pressão **OMRON HEM-7156T** (variantes -BR, -LA, -AP, -AAP),
feita por engenharia reversa do app OMRON connect. Sem nuvem e sem conta OMRON.

## O que faz

- Pareia pelo próprio Home Assistant (grava uma chave do HA no medidor).
- A cada medição o medidor anuncia; o HA conecta em segundos, lê as memórias, guarda o histórico e acerta o relógio do aparelho.
- Sensores: pressão sistólica, diastólica, pulso, pressão arterial média, classificação (AHA), última medição,
  medições guardadas/no aparelho, relógio do aparelho, última sincronização, sinal.
- Binários: batimento irregular e movimento do corpo (última medição).
- Estatísticas de longo prazo no horário real da medição (`omron:<mac>_sistolica`, `_diastolica`, `_pulso`).
- Evento `omron_nova_medicao` por medição nova (com todos os campos), para automações.

## Instalação

[![Abrir no HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=hudsonbrendon&repository=ha-omron&category=integration)
[![Adicionar integração](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=omron)

1. Instale pelo HACS (repositório personalizado) e reinicie o Home Assistant.
2. Com o medidor desligado, segure o botão **Bluetooth** até aparecer um **"P" piscando**.
3. O HA descobre o medidor; abra a descoberta e clique em **Enviar** enquanto o "P" pisca.

Depois disso é só medir: os dados chegam sozinhos quando o medidor anuncia após a medição
(ou ao apertar rapidamente o botão Bluetooth). Pareando no HA, o app OMRON connect precisa parear de novo.

## Limitações

- Precisa de um adaptador Bluetooth **local** do Home Assistant ao alcance do medidor: a chave e o bond BLE ficam
  no BlueZ do host, então proxies ESPHome não conseguem conversar com ele.
- Testado com o HEM-7156T-BR; as outras variantes usam o mesmo mapa de memória, mas não foram testadas.

## Protocolo

Ver [docs/PROTOCOL.md](docs/PROTOCOL.md).
