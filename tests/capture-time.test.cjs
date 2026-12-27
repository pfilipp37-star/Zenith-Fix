const test=require('node:test');
const assert=require('node:assert/strict');
const time=require('../web_navigation/capture-time.js');

test('missing time zone cannot silently inherit the viewer zone',()=>{
  assert.throws(()=>time.resolve('2025-10-03T03:00:32',''),/Choose the time zone/);
});
test('explicit offsets cross date boundaries correctly',()=>{
  assert.equal(time.resolve('2025-10-03T00:15:00','+05:45'),'2025-10-02T18:30:00.000Z');
  assert.equal(time.resolve('2025-10-03T23:15:00','-04:00'),'2025-10-04T03:15:00.000Z');
});
test('original fractions survive second-resolution input',()=>{
  assert.equal(time.resolve('2025-10-03T03:00:32','UTC','2025-10-03T03:00:32.807000+00:00'),'2025-10-03T03:00:32.807Z');
});
test('editing the time cannot reuse the previous instant',()=>{
  assert.equal(time.resolve('2025-10-03T03:00:33','UTC','2025-10-03T03:00:32.807Z'),'2025-10-03T03:00:33.000Z');
});
test('invalid civil dates and clock values are rejected',()=>{
  for(const s of ['2025-02-29T12:00','2024-02-30T12:00','2025-12-01T24:00','2025-12-01T23:60','2025-13-01T12:00',''])
    assert.throws(()=>time.resolve(s,'UTC'));
  assert.equal(time.resolve('2024-02-29T12:00','UTC'),'2024-02-29T12:00:00.000Z');
});
test('offset limits and malformed offsets are rejected',()=>{
  for(const zone of ['+15:00','-13:00','+05:60','5:30','Europe/London'])
    assert.throws(()=>time.resolve('2025-01-01T00:00',zone));
});
test('explicit UTC is invariant to browser time zone',()=>{
  const previous=process.env.TZ;
  try{
    for(const zone of ['UTC','America/New_York','Asia/Kathmandu','Europe/Moscow']){
      process.env.TZ=zone;
      assert.equal(time.resolve('2025-10-03T03:00:32','UTC'),'2025-10-03T03:00:32.000Z');
    }
  }finally{if(previous===undefined)delete process.env.TZ;else process.env.TZ=previous}
});
test('DST skipped and repeated local times require explicit offsets',()=>{
  const previous=process.env.TZ;process.env.TZ='America/New_York';
  try{
    assert.throws(()=>time.resolve('2025-03-09T02:30:00','DEVICE'),/does not exist/);
    assert.throws(()=>time.resolve('2025-11-02T01:30:00','DEVICE'),/occurs twice/);
    assert.equal(time.resolve('2025-11-02T01:30:00','-04:00'),'2025-11-02T05:30:00.000Z');
    assert.equal(time.resolve('2025-11-02T01:30:00','-05:00'),'2025-11-02T06:30:00.000Z');
  }finally{if(previous===undefined)delete process.env.TZ;else process.env.TZ=previous}
});
