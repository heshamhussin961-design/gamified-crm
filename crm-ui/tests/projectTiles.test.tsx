import {afterEach,expect,it,vi} from 'vitest';
import {watchProjectTiles} from '../src/components/ProjectTiles';

function mockLayer() {
  const events=new Map<string,(e:{tile:HTMLElement})=>void>();
  const redraw=vi.fn();
  const layer={
    on:(key:string,fn:(e:{tile:HTMLElement})=>void)=>events.set(key,fn),
    off:(key:string)=>events.delete(key), redraw,
  };
  const report=vi.fn();
  const controller=watchProjectTiles(layer as unknown as Parameters<typeof watchProjectTiles>[0],report);
  return {controller,redraw,report,events,fire:(key:string,tile=document.createElement('img'))=>events.get(key)?.({tile})};
}
afterEach(()=>vi.useRealTimers());

it('keeps partial failures visible and redraws only on request, once per pending retry',()=>{
  const {controller,redraw,report,fire,events}=mockLayer();
  const bad=document.createElement('img');
  fire('tileerror',bad);
  fire('tileload');fire('load');
  expect(report).toHaveBeenLastCalledWith('failed');
  expect(redraw).not.toHaveBeenCalled();
  controller.retry();controller.retry();
  expect(redraw).toHaveBeenCalledTimes(1);
  expect(report).toHaveBeenLastCalledWith('retrying');
  fire('tileunload',bad);
  fire('tileload');fire('load');
  expect(report).toHaveBeenLastCalledWith('ready');
  controller.dispose();
  expect(events.size).toBe(0);
});

it('a stalled retry returns to fallback without automatic requests and disposal cancels the timer',()=>{
  vi.useFakeTimers();
  const {controller,redraw,report,fire}=mockLayer();
  fire('tileerror');controller.retry();
  vi.advanceTimersByTime(16000);
  expect(redraw).toHaveBeenCalledTimes(1);
  expect(report).toHaveBeenLastCalledWith('failed');
  controller.retry();controller.dispose();report.mockClear();
  vi.advanceTimersByTime(16000);
  expect(report).not.toHaveBeenCalled();
});
