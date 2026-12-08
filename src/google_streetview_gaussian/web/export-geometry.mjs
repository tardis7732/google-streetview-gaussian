// Registered panorama yaw: viewer east/up/south -> EDN -> source camera CV.
export function panoramaYaw(worldToPano, direction, opposite = false) {
  const E = worldToPano.flat();
  if (E.length !== 9 || direction.length !== 3 || ![...E, ...direction].every(Number.isFinite)) {
    throw new Error('원본 촬영 방향을 읽지 못했습니다.');
  }
  const d = [direction[0], -direction[1], -direction[2]];
  const x = E[0]*d[0] + E[1]*d[1] + E[2]*d[2];
  const z = E[6]*d[0] + E[7]*d[1] + E[8]*d[2];
  if (Math.hypot(x, z) < 1e-8) throw new Error('수평 방향으로 시선을 돌린 뒤 저장하세요.');
  return ((Math.atan2(x, z)*180/Math.PI + (opposite ? 180 : 0)) % 360 + 360) % 360;
}
