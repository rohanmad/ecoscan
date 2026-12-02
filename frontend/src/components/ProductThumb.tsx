type Props = {
  name: string;
  imageUrl: string | null;
};

export function ProductThumb({ name, imageUrl }: Props) {
  if (!imageUrl) {
    return <div className="thumb placeholder" aria-hidden="true" />;
  }
  return <img className="thumb" src={imageUrl} alt={name} loading="lazy" />;
}
