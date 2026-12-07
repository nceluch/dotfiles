require_relative "../lib/invoice"

RSpec.describe Invoice do
  describe "#total" do
    it "sums line amounts" do
      lines = [InvoiceLine.new(description: "Haul", quantity: 2, unit_price: BigDecimal("10.50"))]
      invoice = Invoice.new(due_date: Date.new(2026, 1, 31), lines: lines)
      expect(invoice.total).to eq(BigDecimal("21.00"))
    end
  end
end
