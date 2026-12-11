# frozen_string_literal: true

require 'minitest/autorun'
require_relative 'check-pages-size'

class PagesSizeTest < Minitest::Test
  def file(path, size, sha = path)
    { 'type' => 'blob', 'path' => path, 'size' => size, 'sha' => sha }
  end

  def tree(*files)
    { 'truncated' => false, 'tree' => files }
  end

  def test_duplicate_source_is_omitted_but_download_and_review_remain
    files = tree(file('output/pdf/sample-english-book.pdf', 100, 'same'),
                 file('pdf/efsp/sample-english-book.pdf', 100, 'same'),
                 file('output/pdf/cross-cultural-leadership-english-book-revised.pdf', 80),
                 file('assets/work/book-covers/sample.png', 50))
    config = { 'exclude' => ['output/pdf/*-english-book.pdf', 'assets/work/book-covers'] }
    result = PagesSize.check(files, config)
    assert_equal 180, result['bytes']
    assert_equal 150, result['excluded_bytes']
  end

  def test_missing_or_different_public_copy_fails
    files = tree(file('output/pdf/sample-english-book.pdf', 100, 'source'),
                 file('pdf/efsp/sample-english-book.pdf', 100, 'outdated'))
    assert_raises(ArgumentError) { PagesSize.check(files, { 'exclude' => ['output'] }) }
  end

  def test_oversized_site_fails_and_counts_duplicate_public_urls_twice
    files = tree(file('a.pdf', 450_000_000, 'same'), file('b.pdf', 450_000_000, 'same'))
    assert_raises(ArgumentError) { PagesSize.check(files, {}) }
  end

  def test_incomplete_metadata_fails
    assert_raises(ArgumentError) { PagesSize.check({ 'truncated' => true, 'tree' => [] }, {}) }
    assert_raises(ArgumentError) { PagesSize.check(tree(file('a.pdf', nil)), {}) }
  end

  def test_include_overrides_exclusion_and_directory_boundary_is_respected
    files = tree(file('drafts/a.txt', 10), file('drafts/keep.txt', 20), file('drafts-other/b.txt', 30))
    result = PagesSize.check(files, { 'exclude' => ['drafts/'], 'include' => ['drafts/keep.txt'] })
    assert_equal 50, result['bytes']
  end

  def test_public_downloads_cannot_be_excluded_to_pass_the_budget
    assert_raises(ArgumentError) do
      PagesSize.check(tree(file('pdf/efsp/sample-english-book.pdf', 100)), { 'exclude' => ['pdf'] })
    end
  end
end
