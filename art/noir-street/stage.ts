import { GumballScene } from '../../src/scenes/call-of-duty/gumball-scene';
import type { MountStage, Shot, Stage } from '../pipeline/stage';

/** The gumball menu's street, with its clock stopped and its camera posed. */
class PosedStreet extends GumballScene implements Stage {
  private shot: Shot | null = null;
  private time = 0;

  freeze(time: number): void {
    this.time = time;
  }

  show(shot: Shot): void {
    this.shot = shot;
  }

  protected override update(): void {
    super.update(this.time, 0);
    if (this.shot !== null) {
      this.camera.fov = this.shot.fov;
      this.camera.position.set(...this.shot.at);
      this.camera.lookAt(...this.shot.look);
      this.camera.updateProjectionMatrix();
    }
  }
}

/** The stage only looks, so nothing it could press does anything. */
const ignore = () => undefined;

export const mount: MountStage = async (container, { preset, time }) =>
  new Promise((resolve, reject) => {
    const street = new PosedStreet(
      container,
      [
        { id: 'home', title: 'Home' },
        { id: 'story', title: 'My story' },
      ],
      {
        onSelect: ignore,
        onEnterStart: ignore,
        onEnter: ignore,
        onMachine: ignore,
        onFail: () => reject(new Error('The street failed to load.')),
        onLost: ignore,
      },
      { reducedMotion: false, selected: null, effects: true, quality: preset },
    );
    street.freeze(time);
    // The scene drops its loading mark once the street is in.
    new MutationObserver((_records, observer) => {
      if (!('loading' in container.dataset)) {
        observer.disconnect();
        resolve(street);
      }
    }).observe(container, { attributes: true });
  });
