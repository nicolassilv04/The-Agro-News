export function formatDate(dateString: string): string {
  try {
    const date = new Date(dateString.includes('T') ? dateString : `${dateString}T12:00:00Z`);
    return date.toLocaleDateString('pt-BR', {
      day: '2-digit',
      month: 'long',
      year: 'numeric',
    });
  } catch {
    return dateString;
  }
}

export function formatTime(dateString: string): string {
  try {
    const date = new Date(dateString);
    return date.toLocaleTimeString('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
}

export function getRelativeTime(dateString: string): string {
  try {
    const target = new Date(dateString.includes('T') ? dateString : `${dateString}T12:00:00Z`);
    const now = new Date();
    const diffMs = now.getTime() - target.getTime();
    const diffHours = Math.round(diffMs / (1000 * 60 * 60));
    const diffDays = Math.round(diffMs / (1000 * 60 * 60 * 24));

    if (diffHours >= 0 && diffHours < 1) return 'há poucos minutos';
    if (diffHours >= 1 && diffHours < 24) return `há ${diffHours} hora${diffHours > 1 ? 's' : ''}`;
    if (diffDays === 1) return 'ontem';
    if (diffDays > 1 && diffDays <= 7) return `há ${diffDays} dias`;
    return formatDate(dateString);
  } catch {
    return dateString;
  }
}

export function getDayOfWeekName(dateString: string): string {
  try {
    const date = new Date(dateString.includes('T') ? dateString : `${dateString}T12:00:00Z`);
    const day = date.toLocaleDateString('pt-BR', { weekday: 'long' });
    return day.split('-')[0].toUpperCase();
  } catch {
    return 'EDIÇÃO';
  }
}

export function truncateText(text: string, maxLength: number): string {
  if (!text || text.length <= maxLength) return text;
  return `${text.substring(0, maxLength)}...`;
}

