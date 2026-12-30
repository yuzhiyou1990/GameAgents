import * as Phaser from 'phaser';
import { boot } from './core/shell.js';

boot(({ host }) => new Promise(resolve => {
  class Main extends Phaser.Scene {
    create() { resolve({}); }
  }
  new Phaser.Game({
    type: Phaser.AUTO, parent: host, backgroundColor: '#17191e',
    scale: { mode: Phaser.Scale.RESIZE }, scene: Main,
  });
}));
