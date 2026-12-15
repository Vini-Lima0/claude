# Plano: app pessoal para a HALO Band (iPhone)

Contexto passado de uma sessão anterior. Leia tudo antes de começar.

## Objetivo
App nativo para iPhone (Swift, SwiftUI, HealthKit) só para uso pessoal, que lê os dados da HALO Band no Apple Health e adiciona o que o app da HALO não tem:
- **Recuperação** (nota 0-100 por dia, estilo Whoop).
- **Carga de treino** (TRIMP, carga aguda vs. crônica; para musculação, esforço percebido × duração).
- **Automações:** notificação de manhã, relatório semanal, widget.
- **Interações:** registrar a nota de esforço (RPE 1-10) logo depois do treino.

O sono o app da HALO já mostra bem, então fica como contexto, não como foco.

## O aparelho
- **HALO Band** (marca brasileira HALO, halodevice.com.br), band sem tela, sem assinatura.
- Sincroniza com o **Apple Health**. O app da HALO **não** tem exportação de dados.
- Os scores 0-100 do app da HALO **não** aparecem no Apple Health.
- Não há API, SDK nem documentação de desenvolvedor.

## O que a HALO grava no Apple Health (fonte `sourceName="HALO"`)
Verificado num export real (apenas 2 dias de dados na época):

| Dado | Identificador HealthKit | Frequência |
|---|---|---|
| FC | `HKQuantityTypeIdentifierHeartRate` (count/min) | a cada 5-10 min |
| HRV | `HKQuantityTypeIdentifierHeartRateVariabilityRMSSD` (ms) | 1 por hora |
| SpO2 | `HKQuantityTypeIdentifierOxygenSaturation` (fração 0-1) | 1 por hora |
| Temperatura da pele | `HKQuantityTypeIdentifierBodyTemperature` (degC) | a cada 30 min |
| Sono | `HKCategoryTypeIdentifierSleepAnalysis` | blocos: AsleepCore, AsleepREM, AsleepDeep, Awake |
| Treinos | `HKWorkout`, tipo TraditionalStrengthTraining | por sessão, com FC média e máxima |

Atenção:
- HRV é **RMSSD** (não SDNN) e só **1 valor por hora**. A recuperação deve usar o HRV do sono.
- Passos, distância e outros dados do export vêm do iPhone, não da band.
- No export, o fuso é `-0300`. No app, use `Calendar` com o fuso do aparelho.

## Cálculos
1. **Linha de base pessoal:** média e desvio móvel (14-28 dias) de HRV do sono, FC de repouso do sono, temperatura.
2. **Recuperação (0-100):** combina o desvio (z-score) do HRV do sono (positivo é bom), da FC de repouso do sono (negativo é bom), da duração do sono e do desvio de temperatura. Pesos ajustáveis. Mostrar "sem linha de base" nos primeiros ~7 dias.
3. **Carga de treino:**
   - TRIMP (Banister ou Edwards) a partir das zonas de FC por treino. Precisa de FC máxima e FC de repouso do usuário.
   - Para musculação, a FC subestima o esforço. Usar **sessão-RPE** (RPE × minutos) como alternativa ou complemento.
   - Carga aguda (7 dias) vs. crônica (28 dias).
4. Mostrar sempre que a recuperação é um **índice**, sem padrão-ouro para validar. Não usar para diagnóstico.

## Arquitetura
- **Pacote Swift (`HaloCore`)** com a lógica pura (baselines, recuperação, carga), com testes `swift test`. Sem dependência de UI nem de HealthKit.
- **App SwiftUI:** tela Hoje, histórico, relatório semanal, entrada de RPE.
- **Armazenamento local** (SwiftData): RPE, caches e configurações. Tudo no aparelho, sem servidor.
- **HealthKit:** pedir permissão de leitura. Considerar `enableBackgroundDelivery` para recalcular quando chegarem dados novos.
- **Notificações locais** (sem push) e **WidgetKit**.
- **Função de desenvolvimento:** importar `exportar.xml` do Apple Health para testar no simulador (o simulador não tem dados da band).

## Fases
1. Protótipo da lógica em Python com os dados reais, para calibrar (já existe um gerador de relatório em `halo-report/`).
2. Portar para `HaloCore` com testes.
3. App SwiftUI com leitura do HealthKit e importação do export.
4. RPE, notificações, widget, relatório semanal.
5. Opcional: Bluetooth direto (ver abaixo).

## Bluetooth e engenharia reversa (opcional, depois)
- Primeiro, testar com o app **nRF Connect** se a band expõe o serviço padrão de FC (`0x180D`, característica `0x2A37`), que pode trazer intervalos RR (dado bruto do HRV). Se sim, não precisa de engenharia reversa.
- Se não, a análise do APK do app da HALO (leitura estática) é o caminho mais seguro para achar UUIDs e formatos.
- **Só leitura.** Não escrever comandos que alterem o firmware da band (risco de danificar o aparelho).
- A band provavelmente aceita um app por vez.

## Restrições e cuidados
- **Privacidade:** dados de saúde não vão para o git. Nunca commitar `exportar.xml`, relatórios com dados reais nem capturas com valores pessoais. Manter `.gitignore` para `*.xml`, `*.zip` e `relatorio*.html`.
- App só para uso pessoal. Conta Apple gratuita expira o app a cada 7 dias; recursos como background delivery do HealthKit podem exigir a conta paga. **Confirmar na prática.**
- Não tratar saídas como orientação médica.

## Perguntas em aberto (confirmar com o usuário)
- Idade ou FC máxima (a data de nascimento está no export, mas confirmar).
- Aceita dar a nota de esforço (RPE) depois de cada treino?
- Conta Apple paga ou gratuita? Versão do Xcode e do iOS?
- Interações desejadas além de RPE, notificação e widget.

## Código existente
Na branch `claude/lucid-dijkstra-2igvkk` do repositório `Vini-Lima0/claude` (PR #4), pasta `halo-report/`: `halo_report.py`, `report.css`, `report.js`. Gera um relatório HTML a partir do export. Uso: `python3 -I halo_report.py exportar.xml relatorio.html`.
