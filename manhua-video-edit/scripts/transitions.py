"""Incoming-shot transitions. Directional names describe camera travel; foreground moves oppositely."""
import math

DIRECTIONS = {'left','right','up','down','up_left','up_right','down_left','down_right'}
NAMES = {'fade','zoom_in','zoom_out'} | {'swipe_'+key for key in DIRECTIONS}


def incoming(shot, policy='crossfade'):
    explicit=shot.get('transition_in')
    if explicit and explicit!='auto':
        if explicit not in NAMES:raise ValueError('Unsupported transition_in: '+str(explicit))
        return explicit
    if policy not in ['crossfade','follow_incoming']:raise ValueError('Unsupported transition policy')
    if policy=='crossfade':return 'fade'
    motion=shot.get('motion','hold')
    if motion in ['zoom_in','zoom_out']:return motion
    direction=motion.removeprefix('pan_')
    # Older sealed packages can label pan_left while their authored camera x
    # increases. Preserve the camera keys; AUTO follows B's actual trajectory.
    keys=shot.get('keyframes')
    if motion.startswith('pan_') and keys and len(keys)>=2:
        dx=float(keys[-1]['x'])-float(keys[0]['x'])
        dy=float(keys[-1]['y'])-float(keys[0]['y'])
        horizontal='right' if dx>1e-7 else 'left' if dx<-1e-7 else ''
        vertical='down' if dy>1e-7 else 'up' if dy<-1e-7 else ''
        direction='_'.join(part for part in (vertical,horizontal) if part)
        if not direction:return 'fade'
    if motion.startswith('pan_') and direction in DIRECTIONS:return 'swipe_'+direction
    return 'fade'


def filter_options(name,duration,offset):
    if name!='fade':raise ValueError('Camera transitions must use full-frame camera_transitions.graph, not slide/wipe/PIP')
    if not all(math.isfinite(v) for v in [duration,offset]) or duration<=0 or offset<0:raise ValueError('Invalid transition timing')
    return f'transition=fade:duration={duration}:offset={offset}'
