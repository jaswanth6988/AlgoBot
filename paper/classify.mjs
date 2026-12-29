// Batch adapter for the Python backtest. Only the nine decision-time moves cross this boundary.
import {readFileSync} from 'node:fs';
import {directionPairs,directions} from './patterns.mjs';
const paths=JSON.parse(readFileSync(0,'utf8'));
console.log(JSON.stringify({names:Object.keys(directionPairs),signals:paths.map(directions)}));
