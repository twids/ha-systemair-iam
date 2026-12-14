# Systemair SAVE IAM Local

[English documentation](README.md)

Styr ett Systemair SAVE-aggregat i Home Assistant via internetmodulens lokala HTTP-gränssnitt. Du kan välja **Låg**, **Normal** eller **Hög**, starta en tidsstyrd vädring och avsluta vädringen i förtid. Integrationen är fristående och använder inga molntjänster.

## Förutsättningar

- Home Assistant 2026.10.4 eller senare.
- En SAVE IAM med stöd för lokala `mread` och `mwrite` samt [rätt register](README.md#protocol). Olika versioner av den fasta programvaran kan fungera olika.
- Home Assistant behöver nå modulen via HTTP på port 80. Använd en privat IPv4-adress eller en lokal IPv6-adress (ULA). Reservera gärna adressen i routern.

**Håll IAM på ett betrott nätverk.** Trafiken är okrypterad. Exponera aldrig modulen mot internet. Den som får använda reglagen i Home Assistant kan påverka ventilationen.

## Installation via HACS

1. Öppna menyn uppe till höger i HACS och välj **Custom repositories**.
2. Lägg till `https://github.com/twids/ha-systemair-iam` med typen **Integration**.
3. Sök upp **Systemair SAVE IAM Local**, hämta integrationen och starta om Home Assistant.

För manuell installation kan du i stället [hämta källkoden](https://github.com/twids/ha-systemair-iam/archive/refs/heads/main.zip). Packa upp den och kopiera hela mappen `custom_components/systemair_iam_local` till `custom_components` i Home Assistants konfigurationsmapp. Starta sedan om Home Assistant.

## Konfigurera

Öppna **Inställningar → Enheter och tjänster → Lägg till integration**. Sök efter **Systemair SAVE IAM Local** och ange enbart modulens IP-adress. Installationen läser status utan att ändra ventilationen. Om adressen ändras kan du konfigurera om samma post och behålla entiteterna.

| Entitet | Funktion |
| --- | --- |
| Driftläge | Visar aktuellt läge, även när extern styrning är aktiv. |
| Manuell fläkthastighet | Välj Låg, Normal eller Hög under manuell drift. I automationer används `low`, `normal` och `high`. |
| Starta vädring | Använder aggregatets inställda tid. Kräver manuell drift och manuell återgång. |
| Avsluta vädring | Återgår till manuell drift vid pågående vädring, även om den startades på väggpanelen. |
| Vädringstid | Inställd tid i minuter. Ändras på aggregatet. |
| Återstående vädringstid | Sekunder kvar under vädring. Visar noll i andra lägen. |
| Manuell återgång | Visar om aggregatet återgår till manuell drift efter ett tidsstyrt läge. |

Alla värden läses tillsammans var 30:e sekund. Kontrollerna spärras vid avbrott, stoppad fläkt eller en manuell nivå som saknar stöd. Auto och avstängning går inte att välja. Kontrollera driftläge och manuell återgång om en knapp är otillgänglig.

## Om något går fel

Vid anslutningsfel, kontrollera IP-adressen och att Home Assistant når modulens lokala HTTP-gränssnitt. Fungerande molnåtkomst räcker inte. En godkänd installation bekräftar bara att status går att läsa.

Inför en ändring läses läget på nytt. Integrationen skickar högst ett skrivkommando, sedan görs upp till tre återläsningar. Ändringen kan ha nått aggregatet även när bekräftelsen saknas. Läs aktuell status eller kontrollera väggpanelen innan du försöker igen. Undvik automatiska omförsök.

Ta bort integrationsposten under Enheter och tjänster för att sluta läsa av aggregatet. Avinstallera sedan via HACS eller ta bort integrationsmappen och starta om Home Assistant. Avinstallationen skickar inget styrkommando.

[Protokoll, testinstruktioner och källor](README.md#protocol) finns i den engelska dokumentationen. Testerna simulerar aggregatet. Rensa bort adresser och andra privata uppgifter innan du delar loggar.
