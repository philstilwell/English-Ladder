# frozen_string_literal: true

require 'json'
require 'yaml'

# A conservative source-size check, not a replacement for Jekyll's build.
# Count even hidden/development files unless explicitly excluded. The 100 MB
# reserve allows for generated HTML and archive overhead below Pages' 1 GB cap.
module PagesSize
  LIMIT = 900_000_000

  def self.matches?(patterns, path)
    patterns.any? do |pattern|
      pattern = pattern.delete_prefix('./').delete_suffix('/')
      File.fnmatch?(pattern, path) || path.start_with?(pattern + '/')
    end
  end

  def self.check(tree, config, limit: LIMIT)
    raise ArgumentError, 'Incomplete GitHub file list; size cannot be verified.' if tree['truncated']
    raise ArgumentError, 'Expected a GitHub tree response.' unless tree['tree'].is_a?(Array)
    raise ArgumentError, 'Expected a Pages configuration mapping.' unless config.is_a?(Hash)
    unless [nil, '', '.', './'].include?(config['source'])
      raise ArgumentError, 'Update this size check before changing the Pages source directory.'
    end
    exclude = config.fetch('exclude', [])
    include_paths = config.fetch('include', [])
    [exclude, include_paths].each do |patterns|
      unless patterns.is_a?(Array) && patterns.all? { |p| p.is_a?(String) && !p.empty? }
        raise ArgumentError, 'Pages include/exclude entries must be nonempty path strings.'
      end
    end
    files = tree['tree'].select { |entry| entry['type'] == 'blob' }
    files.each do |file|
      unless file['size'].is_a?(Integer) && file['size'] >= 0
        raise ArgumentError, "Missing size for #{file['path']}; refusing to undercount."
      end
    end
    omitted, published = files.partition do |file|
      path = file.fetch('path')
      matches?(exclude, path) && !matches?(include_paths, path) &&
        !matches?(include_paths, File.basename(path))
    end
    by_path = published.to_h { |file| [file['path'], file] }
    omitted.each do |file|
      path = file['path']
      if path.start_with?('pdf/efsp/') || path.match?(%r{\Aoutput/pdf/cross-cultural-leadership-english-book-revised\.(pdf|html|epub)\z})
        raise ArgumentError, "Public download or review file must remain published: #{path}"
      end
      next unless path.match?(%r{\Aoutput/pdf/[^/]+-english-book\.pdf\z})

      public_path = path.sub('output/pdf/', 'pdf/efsp/')
      unless file['sha'] && by_path.dig(public_path, 'sha') == file['sha']
        raise ArgumentError, "Excluded source PDF has no identical published copy: #{path}"
      end
    end
    total = published.sum { |file| file['size'] }
    if total >= limit
      raise ArgumentError, format('Pages source estimate is %.1f MB; keep it below %.1f MB. Reduce published assets or review _config.yml.', total / 1e6, limit / 1e6)
    end
    { 'bytes' => total, 'files' => published.length,
      'excluded_bytes' => omitted.sum { |file| file['size'] },
      'headroom_bytes' => limit - total }
  end
end

if $PROGRAM_NAME == __FILE__
  begin
    tree = JSON.parse(File.read(ARGV.fetch(0)))
    config = YAML.safe_load(File.read(ARGV.fetch(1)))
    result = PagesSize.check(tree, config)
    puts format('Pages source estimate: %.1f MB; %.1f MB below the 900 MB warning threshold. Excluded %.1f MB.',
                result['bytes'] / 1e6, result['headroom_bytes'] / 1e6, result['excluded_bytes'] / 1e6)
  rescue ArgumentError, KeyError, JSON::ParserError, Psych::Exception => e
    warn "Pages size check failed: #{e.message}"
    exit 1
  end
end
