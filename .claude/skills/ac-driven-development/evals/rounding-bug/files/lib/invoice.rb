require "bigdecimal"
require_relative "invoice_line"

class Invoice
  STATUSES = %w[draft pushed void].freeze

  attr_reader :lines, :due_date, :credit_memo
  attr_accessor :status

  def initialize(due_date:, status: "draft", credit_memo: false, lines: [])
    @due_date = due_date
    @status = status
    @credit_memo = credit_memo
    @lines = lines
  end

  def total
    lines.sum(BigDecimal("0")) { |line| line.amount }
  end

  def overdue?(today)
    status == "pushed" && today > due_date
  end
end
