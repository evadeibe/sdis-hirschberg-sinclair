| Configuration | Setup | Messages (mean ± sd) | Min–max | Msgs/node | Completion time (units) | Phases | Bound 8n⌈log n⌉−2n | Lynch 8n(1+⌈log n⌉) | Theory time | Correct |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline | 8 nodes, random ID order | 84.2 ± 5.4 | 76–89 | 10.53 | 22.0 ± 0.0 | 4 | 176 | 256 | 22 | 5/5 |
| Scenario 1 | 16 nodes, random ID order | 207.8 ± 10.0 | 192–218 | 12.99 | 46.0 ± 0.0 | 5 | 480 | 640 | 46 | 5/5 |
| Scenario 2 | 8 nodes, IDs sorted clockwise (0..7) | 64 ± 0.0 | 64–64 | 8.0 | 22.0 ± 0.0 | 4 | 176 | 256 | 22 | 5/5 |
| Extra: n=8 bitrev | 8 nodes, bitrev ID order (not required) | 88 ± 0.0 | 88–88 | 11.0 | 22.0 ± 0.0 | 4 | 176 | 256 | 22 | 5/5 |
