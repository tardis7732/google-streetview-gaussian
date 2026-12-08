import test from 'node:test';
import assert from 'node:assert/strict';
import {panoramaYaw} from '../src/google_streetview_gaussian/web/export-geometry.mjs';

test('viewer headings use registered source rotation, including opposite direction',()=>{
  const identity=[[1,0,0],[0,1,0],[0,0,1]];
  assert.equal(panoramaYaw(identity,[0,0,-1]),0);
  assert.equal(panoramaYaw(identity,[1,0,0]),90);
  assert.equal(panoramaYaw(identity,[-1,0,0]),270);
  assert.equal(panoramaYaw(identity,[-1,0,0],true),90);
  assert.equal(panoramaYaw([[0,0,1],[0,1,0],[-1,0,0]],[0,0,-1]),90);
});

test('vertical view and malformed rotation report actionable errors',()=>{
  assert.throws(()=>panoramaYaw([1,0,0,0,1,0,0,0,1],[0,1,0]),/수평/);
  assert.throws(()=>panoramaYaw([1,0,0],[0,0,-1]),/촬영 방향/);
});
