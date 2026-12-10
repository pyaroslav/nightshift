
## Tuning scenarios (6)

| variant | model | correct | model calls / run | failed tool calls | input tok | output tok | s / investigation | Wh | USD |
|---|---|---|---|---|---|---|---|---|---|
| baseline | llama3.2:3b | 0/18 | 1.2 | 6 | 45,139 | 4,303 | 0.3 | 1.11 | 0.00019 |
| baseline | qwen3:8b | 1/18 | 6.8 | 18 | 335,099 | 71,389 | 16.3 | 39.07 | 0.00664 |
| baseline | gemma4:e4b | 9/18 | 8.2 | 18 | 1,143,981 | 78,640 | 10.0 | 22.68 | 0.00386 |
| baseline | mistral-small3.2:latest | 3/18 | 3.2 | 22 | 87,083 | 6,719 | 3.2 | 8.98 | 0.00153 |
| fixed-r2 | llama3.2:3b | 0/18 | 11.0 | 12 | 1,032,984 | 13,297 | 1.7 | 5.74 | 0.00098 |
| fixed-r2 | qwen3:8b | 15/18 | 5.3 | 0 | 182,212 | 53,764 | 10.3 | 27.70 | 0.00471 |
| fixed-r2 | gemma4:e4b | 15/18 | 7.1 | 0 | 285,317 | 45,811 | 4.8 | 11.55 | 0.00196 |
| fixed-r2 | mistral-small3.2:latest | 12/18 | 7.0 | 4 | 282,309 | 6,264 | 4.0 | 11.22 | 0.00191 |
| fixed-r3-nothink | qwen3:8b | 12/18 | 7.7 | 0 | 265,877 | 6,155 | 1.5 | 3.69 | 0.00063 |
| fixed-r3-nothink | gemma4:e4b | 14/18 | 7.7 | 0 | 348,992 | 6,887 | 1.1 | 2.24 | 0.00038 |
| fixed-r3 | llama3.2:3b | 0/18 | 12.0 | 5 | 990,737 | 12,458 | 1.8 | 5.45 | 0.00093 |
| fixed-r3 | qwen3:8b | 15/18 | 5.3 | 0 | 182,212 | 53,764 | 10.3 | 27.68 | 0.00471 |
| fixed-r3 | gemma4:e4b | 15/18 | 7.1 | 0 | 283,365 | 45,197 | 4.7 | 11.42 | 0.00194 |
| fixed-r3 | mistral-small3.2:latest | 12/18 | 6.9 | 0 | 279,025 | 6,190 | 3.9 | 11.08 | 0.00188 |
| fixed-tools-only | llama3.2:3b | 0/18 | 4.0 | 42 | 147,031 | 15,994 | 1.7 | 4.30 | 0.00073 |
| fixed-tools-only | qwen3:8b | 5/18 | 5.6 | 0 | 169,136 | 62,634 | 13.4 | 32.50 | 0.00553 |
| fixed-tools-only | gemma4:e4b | 8/18 | 4.4 | 0 | 187,549 | 49,112 | 4.5 | 12.45 | 0.00212 |
| fixed-tools-only | mistral-small3.2:latest | 8/18 | 7.9 | 0 | 268,709 | 4,378 | 3.7 | 9.80 | 0.00167 |
| fixed | llama3.2:3b | 0/18 | 4.0 | 24 | 137,426 | 7,802 | 0.8 | 2.30 | 0.00039 |
| fixed | qwen3:8b | 15/18 | 5.4 | 0 | 180,613 | 49,965 | 10.1 | 26.69 | 0.00454 |
| fixed | gemma4:e4b | 15/18 | 6.8 | 0 | 262,213 | 43,725 | 4.6 | 11.25 | 0.00191 |
| fixed | mistral-small3.2:latest | 9/18 | 6.1 | 0 | 246,175 | 6,105 | 3.6 | 10.47 | 0.00178 |

| variant | correct | failed tool calls | input tok | output tok | Wh | USD | USD per correct diagnosis |
|---|---|---|---|---|---|---|---|
| baseline | 13/72 | 64 | 1,611,302 | 161,051 | 71.83 | 0.01221 | 0.000939 |
| fixed-r2 | 42/72 | 16 | 1,782,822 | 119,136 | 56.20 | 0.00955 | 0.000227 |
| fixed-r3-nothink | 26/36 | 0 | 614,869 | 13,042 | 5.93 | 0.00101 | 0.000039 |
| fixed-r3 | 42/72 | 5 | 1,735,339 | 117,609 | 55.62 | 0.00946 | 0.000225 |
| fixed-tools-only | 21/72 | 42 | 772,425 | 132,118 | 59.05 | 0.01004 | 0.000478 |
| fixed | 39/72 | 24 | 826,427 | 107,597 | 50.71 | 0.00862 | 0.000221 |

per scenario (turn 1): baseline: bad-deploy=3, pool-exhaustion=0, cert-expiry=4, acquirer-outage=3, disk-full=0, cache-evictions=3; fixed-r2: bad-deploy=9, pool-exhaustion=0, cert-expiry=9, acquirer-outage=9, disk-full=6, cache-evictions=9; fixed-r3-nothink: bad-deploy=5, pool-exhaustion=0, cert-expiry=6, acquirer-outage=3, disk-full=6, cache-evictions=6; fixed-r3: bad-deploy=9, pool-exhaustion=0, cert-expiry=9, acquirer-outage=9, disk-full=6, cache-evictions=9; fixed-tools-only: bad-deploy=8, pool-exhaustion=0, cert-expiry=8, acquirer-outage=3, disk-full=2, cache-evictions=0; fixed: bad-deploy=9, pool-exhaustion=0, cert-expiry=9, acquirer-outage=6, disk-full=6, cache-evictions=9

## Held-out scenarios (2)

| variant | model | correct | model calls / run | failed tool calls | input tok | output tok | s / investigation | Wh | USD |
|---|---|---|---|---|---|---|---|---|---|
| baseline | llama3.2:3b | 0/6 | 5.0 | 5 | 25,867 | 2,350 | 0.8 | 0.65 | 0.00011 |
| baseline | qwen3:8b | 0/6 | 7.5 | 15 | 89,358 | 26,552 | 17.7 | 13.89 | 0.00236 |
| baseline | gemma4:e4b | 0/6 | 11.0 | 9 | 484,977 | 33,672 | 13.8 | 9.78 | 0.00166 |
| baseline | mistral-small3.2:latest | 0/6 | 3.0 | 0 | 19,038 | 1,080 | 2.7 | 1.66 | 0.00028 |
| fixed-r3 | llama3.2:3b | 0/6 | 12.0 | 2 | 297,014 | 3,749 | 1.8 | 1.63 | 0.00028 |
| fixed-r3 | qwen3:8b | 3/6 | 4.8 | 0 | 55,515 | 17,029 | 10.4 | 8.69 | 0.00148 |
| fixed-r3 | gemma4:e4b | 1/6 | 7.7 | 0 | 100,838 | 18,122 | 6.1 | 4.61 | 0.00078 |
| fixed-r3 | mistral-small3.2:latest | 1/6 | 9.5 | 3 | 148,185 | 2,575 | 5.1 | 4.94 | 0.00084 |

| variant | correct | failed tool calls | input tok | output tok | Wh | USD | USD per correct diagnosis |
|---|---|---|---|---|---|---|---|
| baseline | 0/24 | 29 | 619,240 | 63,654 | 25.98 | 0.00442 | nan |
| fixed-r3 | 5/24 | 5 | 601,552 | 41,475 | 19.86 | 0.00338 | 0.000675 |

per scenario (turn 1): baseline: redis-client-leak=0, payments-timeout-config=0; fixed-r3: redis-client-leak=1, payments-timeout-config=4

### spans: spans-baseline.jsonl  (528 model calls, 438 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 69 | 0.19 | 0.24 | 654 | 2146 | 62 | 454 | 299 | 0.0 |
| qwen3:8b | 158 | 2.25 | 4.53 | 2121 | 8432 | 452 | 214 | 395 | 0.0 |
| gemma4:e4b | 183 | 1.19 | 2.25 | 6251 | 23877 | 430 | 425 | 372 | 2.1 |
| mistral-small3.2:latest | 118 | 0.76 | 2.09 | 738 | 1537 | 57 | 98 | 387 | 7.8 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| submit_diagnosis | 86 | 7 | 0 | 0 | 20 | 48 |
| search_logs | 64 | 0 | 0 | 56 | 3890 | 46171 |
| get_dependencies | 43 | 0 | 0 | 0 | 87 | 116 |
| get_metrics | 135 | 51 | 0 | 0 | 1676 | 2705 |
| list_deploys | 77 | 0 | 0 | 32 | 120 | 440 |
| list_services | 21 | 0 | 0 | 0 | 582 | 582 |
| get_runbook | 12 | 6 | 0 | 0 | 128 | 181 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 14, 'mistral-small3.2:latest': 24}
calls sent with re-anchored tools: {'llama3.2:3b': 0, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 0}

### spans: spans-fixed-r2.jsonl  (906 model calls, 768 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 435 | 0.14 | 0.23 | 2375 | 4464 | 31 | 445 | 336 | 0.0 |
| qwen3:8b | 132 | 1.91 | 3.26 | 1380 | 1854 | 407 | 220 | 395 | 0.0 |
| gemma4:e4b | 165 | 0.69 | 1.28 | 1729 | 2423 | 278 | 463 | 361 | 0.1 |
| mistral-small3.2:latest | 174 | 0.60 | 1.22 | 1622 | 2603 | 36 | 97 | 383 | 0.0 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| search_logs | 320 | 0 | 0 | 0 | 404 | 667 |
| get_dependencies | 158 | 0 | 0 | 0 | 93 | 116 |
| list_deploys | 116 | 13 | 0 | 0 | 199 | 398 |
| submit_diagnosis | 79 | 3 | 0 | 0 | 21 | 126 |
| list_services | 77 | 0 | 0 | 0 | 582 | 582 |
| get_metrics | 10 | 0 | 0 | 0 | 220 | 606 |
| get_runbook | 8 | 0 | 0 | 0 | 156 | 174 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 18}
calls sent with re-anchored tools: {'llama3.2:3b': 345, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 113}

### spans: spans-fixed-r3-nothink.jsonl  (372 model calls, 301 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| qwen3:8b | 174 | 0.21 | 0.40 | 1528 | 2147 | 35 | 235 | 362 | 0.0 |
| gemma4:e4b | 198 | 0.16 | 0.33 | 1763 | 2577 | 35 | 512 | 256 | 0.1 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| search_logs | 123 | 0 | 0 | 0 | 323 | 572 |
| get_dependencies | 63 | 0 | 0 | 0 | 92 | 116 |
| list_deploys | 52 | 0 | 0 | 0 | 193 | 372 |
| submit_diagnosis | 36 | 0 | 0 | 0 | 17 | 17 |
| get_metrics | 27 | 0 | 0 | 0 | 174 | 184 |

input tokens fell between consecutive calls of one run (template dropped tools): never
calls sent with re-anchored tools: {'qwen3:8b': 0, 'gemma4:e4b': 0}

### spans: spans-fixed-r3.jsonl  (910 model calls, 777 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 442 | 0.13 | 0.21 | 2241 | 3537 | 28 | 446 | 336 | 0.0 |
| qwen3:8b | 132 | 1.91 | 3.25 | 1380 | 1854 | 407 | 221 | 396 | 0.0 |
| gemma4:e4b | 164 | 0.69 | 1.27 | 1728 | 2423 | 276 | 463 | 361 | 0.1 |
| mistral-small3.2:latest | 172 | 0.60 | 1.22 | 1622 | 2603 | 36 | 97 | 383 | 0.0 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| search_logs | 298 | 0 | 81 | 0 | 350 | 660 |
| get_dependencies | 153 | 0 | 18 | 0 | 103 | 185 |
| list_deploys | 181 | 2 | 84 | 0 | 202 | 398 |
| submit_diagnosis | 76 | 3 | 0 | 0 | 24 | 213 |
| list_services | 51 | 0 | 40 | 0 | 271 | 582 |
| get_metrics | 11 | 0 | 0 | 0 | 214 | 606 |
| get_runbook | 7 | 0 | 0 | 0 | 164 | 174 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 18}
calls sent with re-anchored tools: {'llama3.2:3b': 352, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 111}

### spans: spans-fixed-tools-only.jsonl  (568 model calls, 446 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 131 | 0.33 | 0.80 | 1122 | 2079 | 122 | 452 | 366 | 0.0 |
| qwen3:8b | 136 | 2.17 | 3.90 | 1244 | 1922 | 461 | 218 | 396 | 0.0 |
| gemma4:e4b | 121 | 0.99 | 1.77 | 1550 | 2534 | 406 | 449 | 370 | 0.1 |
| mistral-small3.2:latest | 180 | 0.52 | 1.04 | 1493 | 2354 | 24 | 97 | 377 | 0.0 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| submit_diagnosis | 91 | 42 | 0 | 0 | 68 | 154 |
| search_logs | 104 | 0 | 0 | 0 | 377 | 556 |
| get_runbook | 22 | 0 | 0 | 0 | 129 | 174 |
| list_deploys | 71 | 0 | 0 | 0 | 120 | 372 |
| get_dependencies | 42 | 0 | 0 | 0 | 90 | 116 |
| get_metrics | 114 | 0 | 0 | 0 | 221 | 538 |
| list_services | 2 | 0 | 0 | 0 | 582 | 582 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 59}
calls sent with re-anchored tools: {'llama3.2:3b': 0, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 126}

### spans: spans-fixed.jsonl  (586 model calls, 402 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 132 | 0.20 | 0.32 | 1041 | 1728 | 59 | 460 | 320 | 0.0 |
| qwen3:8b | 134 | 1.81 | 3.28 | 1348 | 1794 | 373 | 212 | 396 | 0.0 |
| gemma4:e4b | 159 | 0.69 | 1.17 | 1649 | 2381 | 275 | 456 | 364 | 0.1 |
| mistral-small3.2:latest | 161 | 0.62 | 1.39 | 1529 | 2114 | 38 | 98 | 377 | 0.0 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| search_logs | 154 | 0 | 0 | 0 | 382 | 560 |
| submit_diagnosis | 75 | 24 | 0 | 0 | 53 | 154 |
| list_deploys | 57 | 0 | 0 | 0 | 127 | 398 |
| get_dependencies | 98 | 0 | 0 | 0 | 90 | 116 |
| get_metrics | 4 | 0 | 0 | 0 | 178 | 184 |
| get_runbook | 14 | 0 | 0 | 0 | 108 | 174 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 60}
calls sent with re-anchored tools: {'llama3.2:3b': 0, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 104}

### spans: spans-heldout-baseline.jsonl  (212 model calls, 162 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 47 | 0.17 | 0.62 | 550 | 1340 | 50 | 472 | 295 | 0.8 |
| qwen3:8b | 57 | 2.24 | 3.65 | 1568 | 3135 | 466 | 220 | 394 | 2.2 |
| gemma4:e4b | 78 | 1.21 | 2.10 | 6218 | 10346 | 432 | 419 | 372 | 2.1 |
| mistral-small3.2:latest | 30 | 0.73 | 1.01 | 635 | 958 | 36 | 100 | 370 | 7.5 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| get_dependencies | 31 | 0 | 0 | 0 | 84 | 116 |
| submit_diagnosis | 28 | 8 | 0 | 0 | 26 | 48 |
| list_services | 12 | 0 | 0 | 0 | 582 | 582 |
| list_deploys | 23 | 6 | 0 | 2 | 218 | 425 |
| search_logs | 17 | 0 | 0 | 17 | 2 | 2 |
| get_metrics | 48 | 12 | 0 | 0 | 1978 | 2639 |
| get_runbook | 3 | 3 | 0 | 0 | 104 | 104 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 8, 'mistral-small3.2:latest': 6}
calls sent with re-anchored tools: {'llama3.2:3b': 0, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 0}

### spans: spans-heldout-fixed-r3.jsonl  (319 model calls, 287 tool calls)

| model | calls | avg s | p95 s | avg in tok | max in tok | avg out tok | tok/s | avg W | cold load s |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | 139 | 0.13 | 0.19 | 2137 | 3326 | 27 | 445 | 321 | 0.0 |
| qwen3:8b | 41 | 1.94 | 3.10 | 1354 | 1762 | 415 | 221 | 394 | 0.0 |
| gemma4:e4b | 58 | 0.80 | 1.33 | 1739 | 2508 | 312 | 457 | 350 | 0.1 |
| mistral-small3.2:latest | 81 | 0.57 | 1.43 | 1829 | 2774 | 32 | 97 | 384 | 0.0 |

| tool | calls | failed | duplicate | empty result | avg result chars | max result chars |
|---|---|---|---|---|---|---|
| get_dependencies | 58 | 0 | 5 | 0 | 94 | 185 |
| search_logs | 103 | 0 | 24 | 0 | 319 | 617 |
| list_deploys | 75 | 3 | 43 | 0 | 207 | 383 |
| submit_diagnosis | 24 | 2 | 0 | 0 | 28 | 144 |
| list_services | 10 | 0 | 8 | 0 | 264 | 582 |
| get_metrics | 4 | 0 | 0 | 0 | 146 | 154 |
| get_runbook | 13 | 0 | 11 | 0 | 177 | 185 |

input tokens fell between consecutive calls of one run (template dropped tools): {'llama3.2:3b': 6}
calls sent with re-anchored tools: {'llama3.2:3b': 109, 'qwen3:8b': 0, 'gemma4:e4b': 0, 'mistral-small3.2:latest': 60}
