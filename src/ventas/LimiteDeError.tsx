/**
 * Si algo de la isla falla al dibujarse, no deja la pantalla en blanco: avisa a quien la monta para
 * que la página que dibujó el servidor —con los mismos números— vuelva a estar a la vista.
 */
import { Component, type ErrorInfo, type ReactNode } from 'react';

interface LimiteDeErrorProps {
  alFallar: () => void;
  children: ReactNode;
}

interface LimiteDeErrorState {
  fallo: boolean;
}

export class LimiteDeError extends Component<LimiteDeErrorProps, LimiteDeErrorState> {
  state: LimiteDeErrorState = { fallo: false };

  static getDerivedStateFromError(): LimiteDeErrorState {
    return { fallo: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // En producción React no escribe el error capturado: se deja a la vista de las herramientas del navegador.
    console.error('La gráfica de ventas no se pudo dibujar.', error, info.componentStack);
    this.props.alFallar();
  }

  render(): ReactNode {
    return this.state.fallo ? null : this.props.children;
  }
}
